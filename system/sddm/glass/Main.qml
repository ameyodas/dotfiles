// Glass: SDDM login screen that matches the hyprlock lock screen (~/.config/hypr/hyprlock.conf).
// Blurred, dimmed wallpaper; date and big clock above, a pill password field below; the session
// picker bottom-left (shown on hover) and power buttons bottom-right. Enter logs in, Esc clears the
// field. With more than one monitor, the field and the buttons are on the primary one only; the
// others show the wallpaper and the clock. Fades in from black (the boot splash's) and out on login.
import QtQuick
import QtQuick.Effects

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "black"

    readonly property color accent: config.stringValue("accent") || "#ffffff"
    readonly property bool clock24: config.stringValue("clock24") === "true"
    readonly property real u: Math.min(width / 1920, height / 1080)   // scale everything from a 1080p layout
    readonly property string uiFont: "SF Pro Text"
    readonly property string iconFont: "tabler-icons"

    property int userIndex: userModel.lastIndex >= 0 ? userModel.lastIndex : 0
    property int sessionIndex: sessionModel.lastIndex >= 0 ? sessionModel.lastIndex : 0
    property bool failed: false
    property bool busy: false
    // SDDM draws this file once per monitor; primaryScreen is false on all but one ("undefined" in test mode)
    readonly property bool primary: typeof primaryScreen === "undefined" || primaryScreen

    // Model rows, read through hidden delegates (SDDM's models only expose roles to delegates)
    Repeater { id: users; model: userModel
        delegate: Item { required property string name; required property string realName } }
    Repeater { id: sessions; model: sessionModel
        delegate: Item { required property string name } }
    function userName() { const u = users.itemAt(userIndex); return u ? u.name : userModel.lastUser }
    function userLabel() { const u = users.itemAt(userIndex); return u ? (u.realName || u.name) : userModel.lastUser }
    function sessionName() { const s = sessions.itemAt(sessionIndex); return s ? s.name : "" }

    function login() {
        if (busy) return
        busy = true
        failed = false
        sddm.login(userName(), password.text, sessionIndex)
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            root.busy = false
            root.failed = true
            password.text = ""
            shake.restart()
            password.forceActiveFocus()
        }
        function onLoginSucceeded() { root.busy = false; fadeOut.start() }
    }

    // ---- background: the desktop wallpaper, blurred and dimmed like hyprlock ----
    Image {
        id: wallpaper
        anchors.fill: parent
        source: config.stringValue("background") || "background.jpg"
        fillMode: Image.PreserveAspectCrop
        // Loaded small and scaled up smoothly: a cheap first blur pass, and it keeps the
        // MultiEffect blur below from looking blocky.
        sourceSize.width: 160
        smooth: true
        mipmap: true
        visible: false
    }
    MultiEffect {
        anchors.fill: parent
        source: wallpaper
        blurEnabled: true
        blurMax: 32
        blur: 1.0
        saturation: 0.15
        autoPaddingEnabled: false
    }
    Rectangle { anchors.fill: parent; color: "black"; opacity: 0.4 }

    // ---- date + clock ----
    Text {
        id: dateLine         // not "date": that would shadow the timer's date property below, and the clock would stop
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: clock.top
        anchors.bottomMargin: -4 * root.u
        font.family: "SF Pro Display"; font.weight: Font.DemiBold
        font.pixelSize: 20 * root.u
        color: Qt.rgba(1, 1, 1, 0.8)
        text: Qt.formatDate(now.date, "dddd, d MMMM")
    }
    Text {
        id: clock
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: -220 * root.u
        font.family: "SF Pro Display"; font.weight: Font.Bold
        font.pixelSize: 146 * root.u
        color: Qt.rgba(1, 1, 1, 0.92)
        text: root.clock24 ? Qt.formatTime(now.date, "H:mm")
                            : ((now.date.getHours() % 12) || 12) + Qt.formatTime(now.date, ":mm")
    }
    Timer {
        id: now
        property date date: new Date()
        interval: 1000; running: true; repeat: true
        onTriggered: date = new Date()
    }

    // ---- who's logging in (click to switch when there's more than one user) ----
    Text {
        id: who
        visible: root.primary
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: field.top
        anchors.bottomMargin: 14 * root.u
        font.family: root.uiFont; font.weight: Font.Medium
        font.pixelSize: 15 * root.u
        color: Qt.rgba(1, 1, 1, 0.85)
        text: (users.count >= 0 ? root.userLabel() : "") + (users.count > 1 ? "  " : "")
        MouseArea {
            anchors.fill: parent
            enabled: users.count > 1
            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: { root.userIndex = (root.userIndex + 1) % users.count; password.forceActiveFocus() }
        }
    }

    // ---- password pill ----
    Rectangle {
        id: field
        visible: root.primary
        width: 220 * root.u; height: 38 * root.u
        radius: height / 2
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: 200 * root.u
        color: Qt.rgba(1, 1, 1, 0.12)
        border.width: 1
        border.color: root.failed ? "#ed5f6e"
                    : keyboard.capsLock ? "#f0aa50"
                    : password.activeFocus ? Qt.alpha(root.accent, 0.8) : Qt.rgba(1, 1, 1, 0.25)
        Behavior on border.color { ColorAnimation { duration: 150 } }

        transform: Translate { id: nudge }
        SequentialAnimation {
            id: shake
            NumberAnimation { target: nudge; property: "x"; to: 10; duration: 50 }
            NumberAnimation { target: nudge; property: "x"; to: -10; duration: 50 }
            NumberAnimation { target: nudge; property: "x"; to: 6; duration: 50 }
            NumberAnimation { target: nudge; property: "x"; to: 0; duration: 50 }
        }

        TextInput {
            id: password
            anchors.fill: parent
            anchors.leftMargin: 18 * root.u; anchors.rightMargin: 18 * root.u
            verticalAlignment: TextInput.AlignVCenter
            horizontalAlignment: TextInput.AlignHCenter
            echoMode: TextInput.Password
            cursorDelegate: Item {}     // the dots are feedback enough; a caret would sit on the placeholder
            passwordCharacter: "●"
            font.family: root.uiFont
            font.pixelSize: 11 * root.u
            font.letterSpacing: 3 * root.u
            color: Qt.rgba(1, 1, 1, 0.9)
            selectionColor: Qt.alpha(root.accent, 0.4)
            clip: true
            focus: true
            enabled: !root.busy && root.primary
            Component.onCompleted: if (root.primary) forceActiveFocus()
            onTextChanged: if (text.length) root.failed = false
            Keys.onReturnPressed: root.login()
            Keys.onEnterPressed: root.login()
            Keys.onEscapePressed: text = ""
        }
        Row {      // placeholder, or why the last try failed
            anchors.centerIn: parent
            visible: password.text.length === 0
            spacing: 6 * root.u
            Text {     // lock icon: its own label in the icon font (inside SF Pro text another font's glyph shows)
                anchors.verticalCenter: parent.verticalCenter
                visible: !root.busy && !root.failed
                font.family: root.iconFont
                font.pixelSize: 14.4 * root.u      // 1.2 x the text beside it, like every icon on the desktop
                color: Qt.rgba(1, 1, 1, 0.67)
                text: ""
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                font.family: root.uiFont
                font.pixelSize: 12 * root.u
                color: Qt.rgba(1, 1, 1, root.failed ? 0.87 : 0.67)
                textFormat: Text.PlainText
                text: root.busy ? "Signing in…"
                    : root.failed ? "Wrong password"
                    : "Enter password"
            }
        }
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: field.bottom
        anchors.topMargin: 10 * root.u
        visible: keyboard.capsLock && root.primary
        font.family: root.uiFont
        font.pixelSize: 11 * root.u
        color: "#f0aa50"
        text: "Caps Lock is on"
    }

    // ---- bottom-left: session (click to cycle); hidden until the mouse is in that corner ----
    MouseArea {
        id: sessionCorner
        visible: root.primary && sessions.count > 1
        anchors.left: parent.left; anchors.bottom: parent.bottom
        width: Math.max(320 * root.u, sessionRow.width + 80 * root.u); height: 110 * root.u
        hoverEnabled: true
        cursorShape: sessionMouse.containsMouse ? Qt.PointingHandCursor : Qt.ArrowCursor
        Item {
            anchors.left: parent.left; anchors.bottom: parent.bottom
            anchors.leftMargin: 40 * root.u; anchors.bottomMargin: 36 * root.u
            width: sessionRow.width; height: sessionRow.height
            opacity: sessionMouse.containsMouse ? 1 : sessionCorner.containsMouse ? 0.75 : 0
            Behavior on opacity { NumberAnimation { duration: 180 } }
            Row {
                id: sessionRow
                spacing: 8 * root.u
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    font.family: root.iconFont; font.pixelSize: 17 * root.u
                    color: "white"; text: ""
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    font.family: root.uiFont; font.pixelSize: 14 * root.u
                    color: "white"
                    text: (sessions.count >= 0 ? root.sessionName() : "")
                }
            }
            MouseArea {
                id: sessionMouse
                anchors.fill: parent; anchors.margins: -8
                hoverEnabled: true
                onClicked: { root.sessionIndex = (root.sessionIndex + 1) % sessions.count; password.forceActiveFocus() }
            }
        }
    }

    // ---- bottom-right: suspend, restart, shut down ----
    Row {
        visible: root.primary
        anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.rightMargin: 40 * root.u; anchors.bottomMargin: 32 * root.u
        spacing: 22 * root.u
        Repeater {
            model: [
                { icon: "", tip: "Suspend",   ok: sddm.canSuspend,  act: function() { sddm.suspend() } },
                { icon: "", tip: "Restart",   ok: sddm.canReboot,   act: function() { sddm.reboot() } },
                { icon: "", tip: "Shut down", ok: sddm.canPowerOff, act: function() { sddm.powerOff() } },
            ]
            delegate: Text {
                required property var modelData
                visible: modelData.ok
                font.family: root.iconFont; font.pixelSize: 20 * root.u
                color: "white"
                opacity: hover.containsMouse ? 1 : 0.7
                text: modelData.icon
                MouseArea {
                    id: hover
                    anchors.fill: parent; anchors.margins: -8
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: parent.modelData.act()
                }
            }
        }
    }

    // ---- fade: in from black (where the boot splash leaves off), out to black on login ----
    Rectangle {
        id: veil
        anchors.fill: parent
        color: "black"
        opacity: 1
        Component.onCompleted: fadeIn.start()
        NumberAnimation { id: fadeIn; target: veil; property: "opacity"; to: 0; duration: 450; easing.type: Easing.OutCubic }
        NumberAnimation { id: fadeOut; target: veil; property: "opacity"; to: 1; duration: 220; easing.type: Easing.InCubic }
    }
}
