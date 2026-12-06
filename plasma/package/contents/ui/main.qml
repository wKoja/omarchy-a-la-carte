// One Omarchy bar widget, run by the oalc host, shown in a Plasma panel.
// Text route: the widget's text in Plasma's font and colours, fed by the
// host's bridge socket. Pixel route: the frames the host renders, 1:1.
// The panel shows the full representation inline (Plasma 6.8 never built the
// compact one for this applet; spec Spike S4). Inline, Plasma shows no
// tooltip of its own, so the representation brings a ToolTipArea.
import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PlasmaComponents3
import org.kde.kirigami as Kirigami
import oalc.plasma

PlasmoidItem {
    id: root

    readonly property string pluginId: Plasmoid.configuration.pluginId
    readonly property bool pixel: Plasmoid.configuration.route === "pixel"
    readonly property int scale: Plasmoid.configuration.scale

    preferredRepresentation: fullRepresentation
    toolTipMainText: ""
    toolTipSubText: ""

    OalcBridge {
        id: bridge
        pluginId: root.pluginId
        watch: !root.pixel
    }

    fullRepresentation: PlasmaCore.ToolTipArea {
        id: tip

        // Ids inside this component are invisible to the root, so the state lives here.
        readonly property bool down: root.pixel ? frame.stale : (!bridge.connected || bridge.cssClass === "oalc-down")
        readonly property int padding: Kirigami.Units.smallSpacing

        Layout.minimumWidth: content.implicitWidth + 2 * padding
        Layout.preferredWidth: Layout.minimumWidth
        Layout.maximumWidth: Layout.minimumWidth
        Layout.fillHeight: true

        mainText: down ? "oalc host is not running" : bridge.tooltip
        active: mainText !== ""

        // A pixel widget's tooltip is fetched when the pointer enters, so it can
        // arrive mid-hover, after the area decided there was nothing to show.
        Connections {
            target: bridge
            function onTooltipChanged() {
                if (tip.containsMouse && tip.mainText !== "") tip.showToolTip()
            }
        }

        MouseArea {
            id: area
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
            hoverEnabled: true
            onEntered: if (root.pixel) bridge.fetchTooltip()
            onClicked: mouse => {
                const button = mouse.button === Qt.RightButton ? "right" : mouse.button === Qt.MiddleButton ? "middle" : "left"
                // The pointer's x on its screen and the screen's name: the host
                // opens the widget's panel right there.
                bridge.click(button, Math.round(area.mapToGlobal(mouse.x, 0).x - area.Screen.virtualX), area.Screen.name)
            }

            WheelHandler {
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel: event => {
                    if (event.angleDelta.y !== 0) bridge.scroll(event.angleDelta.y > 0 ? 120 : -120)
                }
            }
        }

        Item {
            id: content
            anchors.centerIn: parent
            implicitWidth: root.pixel ? frame.implicitWidth : (label.visible ? label.implicitWidth : placeholder.implicitWidth)
            implicitHeight: parent.height

            PlasmaComponents3.Label {
                id: label
                anchors.centerIn: parent
                visible: !root.pixel && !tip.down
                text: bridge.text
                textFormat: Text.PlainText
                color: bridge.cssClass === "active" ? Kirigami.Theme.highlightColor : Kirigami.Theme.textColor
                opacity: bridge.cssClass === "dimmed" ? 0.5 : 1
            }

            // Shown while the host is down, so the panel doesn't reflow and
            // the problem is visible.
            Kirigami.Icon {
                id: placeholder
                anchors.centerIn: parent
                visible: !root.pixel && tip.down
                implicitWidth: Kirigami.Units.iconSizes.small
                implicitHeight: Kirigami.Units.iconSizes.small
                source: "application-x-addon"
                opacity: 0.4
            }

            OalcFrame {
                id: frame
                anchors.centerIn: parent
                visible: root.pixel
                width: implicitWidth
                height: implicitHeight
                pluginId: root.pixel ? root.pluginId : ""
                // The host renders the widget at the hidden bar's height; keep
                // the middle, never scaled. The applet sits inside the panel's
                // padding, so the frame may use some of it (as Waybar's crop
                // of bar height - 4 does): 28 px applet -> 36 px in a 44 px panel.
                cropHeight: Math.max(1, Math.round(tip.height + 2 * Kirigami.Units.smallSpacing))
                cropWidth: root.scale > 1 ? cropHeight : 0
                opacity: stale ? 0.4 : 1
            }
        }
    }
}
