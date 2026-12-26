/* tray-reveal: a waybar plugin that slides the tray drawer open for a few seconds when an icon
 * appears in it, then closes it again. Waybar's drawer only opens on hover and has no command for it.
 *
 * It uses waybar's own plugin interface (man waybar-cffi, ABI 2) and plain GTK: from its own invisible
 * place inside the drawer it finds the GtkRevealer around it and the box named "tray", and does what
 * waybar does on hover. If waybar can't load it, or a later waybar builds the drawer differently, it
 * does nothing and the drawer still opens on hover.
 *
 * Built into ~/.local/lib/waybar/ by `desk tray-reveal`. In waybar's config, inside the drawer group:
 *   "cffi/tray-reveal": { "module_path": ".local/lib/waybar/tray-reveal.so", "seconds": 4 }
 */
#include <gtk/gtk.h>
#include <stdlib.h>
#include <string.h>

typedef struct wbcffi_module wbcffi_module;
typedef struct {
    wbcffi_module *obj;
    const char *waybar_version;
    GtkContainer *(*get_root_widget)(wbcffi_module *);
    void (*queue_update)(wbcffi_module *);
} wbcffi_init_info;
typedef struct { const char *key, *value; } wbcffi_config_entry;

#define EXPORT __attribute__((visibility("default")))
EXPORT const size_t wbcffi_version = 2;

#define QUIET 20            /* seconds after the bar starts: every app's icon is new then */

static const char *const SHOWN[] = {"show", "parent-set"};

typedef struct {
    GtkWidget *root, *revealer, *group, *hover, *tray;     /* NULL again once GTK destroys them */
    double seconds;
    gint64 started;
    guint find, timer;
    gulong hooks[2];
    int tries;
    gboolean inside;        /* the pointer is over the drawer: waybar closes it when it leaves */
} Reveal;

static void keep(GtkWidget **slot, GtkWidget *w) {
    *slot = w;
    if (w) g_object_add_weak_pointer(G_OBJECT(w), (gpointer *)slot);
}

static void drop(GtkWidget **slot, gpointer data) {
    if (!*slot) return;
    g_signal_handlers_disconnect_by_data(*slot, data);
    g_object_remove_weak_pointer(G_OBJECT(*slot), (gpointer *)slot);
    *slot = NULL;
}

/* the same three things waybar does in Group::show_group and hide_group */
static void set_open(Reveal *r, gboolean open) {
    if (!r->revealer || !r->group) return;
    GtkStyleContext *style = gtk_widget_get_style_context(r->group);
    if (open) {
        gtk_widget_set_state_flags(r->group, GTK_STATE_FLAG_PRELIGHT, FALSE);
        gtk_style_context_add_class(style, "expanded");
    } else {
        gtk_widget_unset_state_flags(r->group, GTK_STATE_FLAG_PRELIGHT);
        gtk_style_context_remove_class(style, "expanded");
    }
    gtk_revealer_set_reveal_child(GTK_REVEALER(r->revealer), open);
}

static gboolean on_time(gpointer data) {
    Reveal *r = data;
    if (!r->inside && gtk_grab_get_current()) return G_SOURCE_CONTINUE;     /* an icon's menu is open */
    r->timer = 0;
    if (!r->inside) set_open(r, FALSE);
    return G_SOURCE_REMOVE;
}

/* Any widget of the bar was shown or got a parent: is it an icon in the tray? (Waybar adds icons with
 * gtk_box_pack_start, which doesn't send the box's "add" signal, so this listens to all of them.) */
static gboolean on_widget(GSignalInvocationHint *hint, guint n, const GValue *args, gpointer data) {
    Reveal *r = data;
    GtkWidget *w = g_value_get_object(&args[0]);
    (void)hint, (void)n;
    if (!r->tray || !w || gtk_widget_get_parent(w) != r->tray || !gtk_widget_get_visible(w)) return TRUE;
    if (g_get_monotonic_time() - r->started < QUIET * G_USEC_PER_SEC || r->inside) return TRUE;
    set_open(r, TRUE);
    if (r->timer) g_source_remove(r->timer);
    r->timer = g_timeout_add((guint)(r->seconds * 1000), on_time, r);
    return TRUE;            /* keep listening */
}

static gboolean on_cross(GtkWidget *w, GdkEventCrossing *e, gpointer data) {
    Reveal *r = data;
    (void)w;
    if (e->type == GDK_ENTER_NOTIFY) r->inside = TRUE;
    else if (e->detail != GDK_NOTIFY_INFERIOR) r->inside = FALSE;
    return FALSE;
}

static void find_tray(GtkWidget *w, gpointer slot) {
    GtkWidget **found = slot;
    if (*found) return;
    if (GTK_IS_BOX(w) && g_strcmp0(gtk_widget_get_name(w), "tray") == 0) *found = w;
    else if (GTK_IS_CONTAINER(w)) gtk_container_foreach(GTK_CONTAINER(w), find_tray, slot);
}

/* waybar puts the plugin into the drawer after creating it, so look a little later */
static gboolean on_find(gpointer data) {
    Reveal *r = data;
    GtkWidget *revealer = r->root ? gtk_widget_get_ancestor(r->root, GTK_TYPE_REVEALER) : NULL, *tray = NULL;
    if (revealer) find_tray(revealer, &tray);
    GtkWidget *group = revealer ? gtk_widget_get_parent(revealer) : NULL;
    GtkWidget *hover = group ? gtk_widget_get_parent(group) : NULL;
    if (!tray || !hover) {
        if (++r->tries < 20) return G_SOURCE_CONTINUE;
        g_message("tray-reveal: no tray drawer around me, so nothing to do");
        r->find = 0;
        return G_SOURCE_REMOVE;
    }
    keep(&r->revealer, revealer);
    keep(&r->group, group);
    keep(&r->hover, hover);
    keep(&r->tray, tray);
    g_signal_connect(hover, "enter-notify-event", G_CALLBACK(on_cross), r);
    g_signal_connect(hover, "leave-notify-event", G_CALLBACK(on_cross), r);
    for (int i = 0; i < 2; i++)
        r->hooks[i] = g_signal_add_emission_hook(g_signal_lookup(SHOWN[i], GTK_TYPE_WIDGET), 0, on_widget, r, NULL);
    r->find = 0;
    return G_SOURCE_REMOVE;
}

EXPORT void *wbcffi_init(const wbcffi_init_info *info, const wbcffi_config_entry *config, size_t n) {
    Reveal *r = g_new0(Reveal, 1);
    r->seconds = 4;
    for (size_t i = 0; i < n; i++)
        if (strcmp(config[i].key, "seconds") == 0 && g_ascii_strtod(config[i].value, NULL) > 0)
            r->seconds = g_ascii_strtod(config[i].value, NULL);
    r->started = g_get_monotonic_time();
    keep(&r->root, GTK_WIDGET(info->get_root_widget(info->obj)));
    gtk_widget_set_no_show_all(r->root, TRUE);              /* it has nothing to show */
    gtk_widget_hide(r->root);
    r->find = g_timeout_add(500, on_find, r);
    return r;
}

EXPORT void wbcffi_deinit(void *instance) {
    Reveal *r = instance;
    if (r->find) g_source_remove(r->find);
    if (r->timer) g_source_remove(r->timer);
    for (int i = 0; i < 2; i++)
        if (r->hooks[i]) g_signal_remove_emission_hook(g_signal_lookup(SHOWN[i], GTK_TYPE_WIDGET), r->hooks[i]);
    drop(&r->tray, r);
    drop(&r->hover, r);
    drop(&r->group, r);
    drop(&r->revealer, r);
    drop(&r->root, r);
    g_free(r);
}

/* waybar calls these without checking that they're there */
EXPORT void wbcffi_update(void *instance) { (void)instance; }
EXPORT void wbcffi_refresh(void *instance, int signal) { (void)instance; (void)signal; }
EXPORT void wbcffi_doaction(void *instance, const char *name) { (void)instance; (void)name; }
