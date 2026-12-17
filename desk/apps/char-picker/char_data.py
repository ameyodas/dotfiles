"""The picker's characters: the emoji, kaomoji, symbol and Unicode lists, how a search matches and
ranks them, and the remembered state (recents, skin tone, last tab). No GTK in here."""
import json
import os
import unicodedata

# CHARS_PREVIEW=1: a plain window that opens at once (for checking the design, e.g. under
# GDK_BACKEND=broadway); no layer shell, no keyboard grab.
PREVIEW = os.environ.get("CHARS_PREVIEW", "")

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
EMOJI_FILE = "/usr/share/rofi-emoji/all_emojis.txt"
KAOMOJI_FILE = os.path.join(HERE, "kaomoji.tsv")
STATE = f"{HOME}/.local/state/char-picker.json"
TONES = ["", "light", "medium-light", "medium", "medium-dark", "dark"]
EMOJI_GROUPS = {"Smileys & Emotion": "Smileys", "People & Body": "People", "Animals & Nature": "Nature",
                "Food & Drink": "Food", "Travel & Places": "Travel", "Activities": "Activities",
                "Objects": "Objects", "Symbols": "Symbols", "Flags": "Flags"}
SYMBOLS = {
    "Arrows": "←→↑↓↔↕⇐⇒⇑⇓⇔↩↪↖↗↘↙➜⟵⟶⟷↻↺⤴⤵⇄⇅",
    "Maths": "×÷±∓≈≠≡≤≥∞√∑∏∫∂∆∇∈∉⊂⊆∪∩∅∀∃¬∧∨⊕°′″‰½⅓¼¾¹²³ⁿπµ∝∴∵",
    "Currency": "₹€£¥$¢₩₽₺₿₫₱฿₦₪",
    "Typography": "—–…•·«»‹›“”‘’„¶§†‡©®™№¿¡‽※⁂",
    "Keys": "⌘⌥⇧⌃⎋⏎↵⌫⌦⇥⇤␣⇪⏏⏻⏯⏭⏮⏸⏹⏺",
    "Greek": "αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΦΨΩ",
    "Marks": "✓✔✗✘☐☑☒★☆✦✧♥♡♦♣♠●○◆◇■□▲△▼▽◀▶◉◎⚑⚐⚠☀☁☂☃♪♫⌛⏳",
    "Box": "─│┌┐└┘├┤┬┴┼═║╔╗╚╝╭╮╰╯░▒▓█",
}


class Ch:
    __slots__ = ("value", "name", "words", "group", "tones")

    def __init__(self, value, name, group, words=""):
        self.value, self.name, self.group = value, name, group
        self.words = f"{name} {words} {group}".lower()
        self.tones = None                         # emoji: [base, light, ..., dark] when it has them


def load_emoji():
    out, by_name = [], {}
    try:
        lines = open(EMOJI_FILE, encoding="utf-8").read().splitlines()
    except OSError:
        return out
    for line in lines:
        parts = line.split("\t")
        if len(parts) < 4 or parts[1] not in EMOJI_GROUPS:
            continue
        value, group, name = parts[0], EMOJI_GROUPS[parts[1]], parts[3]
        if ": " in name and "skin tone" in name:
            base, tone = name.split(": ", 1)
            tone = tone.removesuffix(" skin tone")
            if tone in TONES and base in by_name:
                ch = by_name[base]
                ch.tones = ch.tones or [ch.value] + [None] * 5
                ch.tones[TONES.index(tone)] = value
            continue
        if name in by_name:                        # the unqualified twin of an emoji already listed
            continue
        ch = Ch(value, name, group, parts[4].replace("|", " ") if len(parts) > 4 else "")
        by_name[name] = ch
        out.append(ch)
    return out


def load_kaomoji():
    out = []
    try:
        for line in open(KAOMOJI_FILE, encoding="utf-8"):
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2:
                out.append(Ch(parts[1], parts[2] if len(parts) > 2 else parts[0], parts[0]))
    except OSError:
        pass
    return out


def load_symbols():
    return [Ch(c, unicodedata.name(c, "").lower(), group) for group, chars in SYMBOLS.items() for c in chars]


def load_unicode():
    """Every named character (no controls, private use or the numbered CJK/Hangul names)."""
    out = []
    for cp in range(0x20, 0x110000):
        c = chr(cp)
        if unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Cn"):
            continue
        name = unicodedata.name(c, "")
        if not name or name.startswith(("CJK UNIFIED", "CJK COMPATIBILITY IDEOGRAPH", "HANGUL SYLLABLE",
                                        "TANGUT", "KHITAN", "NUSHU", "VARIATION SELECTOR")):
            continue
        out.append(Ch(c, name.lower(), "Unicode"))
    return out


def match(ch, q):
    return all(w in ch.words for w in q.split())


def rank(ch, q, recent, by_length=True):
    """Lower is better: used recently, the name is the query, starts with it, has its words as
    whole words, contains it; then keyword-only matches. Shorter names first within each
    (kaomoji: in the order of the file)."""
    name, words = ch.name.lower(), q.split()
    if ch.value in recent:
        return (0, recent[ch.value])
    name_words = [w.removesuffix("wards") for w in name.replace("-", " ").split()]   # rightwards -> right
    if name == q:
        tier = 1
    elif name.startswith(q):
        tier = 2
    elif all(w in name_words for w in words):
        tier = 3
    elif all(any(nw.startswith(w) for nw in name_words) for w in words):
        tier = 4
    elif all(w in name for w in words):
        tier = 5
    else:
        tier = 6
    return (tier, len(name) if by_length else 0)


def load_state():
    try:
        with open(STATE) as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    s.setdefault("recent", {})
    s.setdefault("tone", 0)
    s.setdefault("tab", "Emoji")
    return s


def save_state(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)

