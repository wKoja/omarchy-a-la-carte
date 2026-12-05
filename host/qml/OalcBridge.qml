import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons as Commons

// oalc bridge: serves the ghost bar's widgets to Waybar.
//
// Socket $OALC_RUNTIME_DIR/bridge.sock, one JSON request per line:
//   {"op":"watch","id":ID}                  -> state line now, then on every change
//   {"op":"click","id":ID,"button":B,"x":X?,"monitor":M?} -> {"ok":true} | {"ok":false,"error":E}
//   {"op":"scroll","id":ID,"delta":N}       -> {"ok":...}
//   {"op":"tooltip","id":ID}                -> {"tooltip":T}
// State line: {"id":ID,"text":T,"tooltip":T,"class":"active"|"dimmed"|"oalc-down"|""}
//
// Frames: bar entries with "oalcRender": "pixel" are grabbed every
// OALC_FRAME_MS at "oalcScale" into $OALC_RUNTIME_DIR/<id>.png.
Item {
  id: root

  required property var bar
  property bool enabled: false

  visible: false

  readonly property string runtimeDir: Quickshell.env("OALC_RUNTIME_DIR") || Quickshell.env("XDG_RUNTIME_DIR") + "/oalc"
  readonly property int frameMs: Number(Quickshell.env("OALC_FRAME_MS")) || 33

  // Sockets that sent "watch" and are still connected.
  property var watchers: []
  // One anchor proxy per bar window: [{ window, item }].
  property var proxies: []
  // Grabs in flight, keyed by module name: skip a module until its previous
  // grab's callback has run, so piled-up grabs can't race each other.
  property var frameInFlight: ({})

  // The widget's primary button: the first descendant that behaves like a
  // WidgetButton/BarIconButton (triggerPress + tooltipText).
  function findButton(item) {
    if (!item) return null
    if (typeof item.triggerPress === "function" && typeof item.tooltipText === "string") return item
    var kids = item.children || []
    for (var i = 0; i < kids.length; i++) {
      var found = findButton(kids[i])
      if (found) return found
    }
    return null
  }

  function slotsFor(id) {
    var out = []
    var slots = root.bar.moduleSlots || []
    for (var i = 0; i < slots.length; i++) {
      var slot = slots[i]
      if (slot && slot.activeItem && slot.moduleName === id) out.push(slot)
    }
    return out
  }

  // The widget instance on `monitor`, else the first one.
  function widget(id, monitor) {
    var slots = slotsFor(id)
    for (var i = 0; i < slots.length; i++) {
      if (monitor && root.bar.slotScreenName(slots[i]) === monitor) return slots[i].activeItem
    }
    return slots.length ? slots[0].activeItem : null
  }

  function widgetState(id) {
    var btn = findButton(widget(id, ""))
    if (!btn) return { id: id, text: "", tooltip: "", "class": "oalc-down" }
    return {
      id: id,
      text: String(btn.text || ""),
      tooltip: String(btn.tooltipText || ""),
      "class": btn.active === true ? "active" : btn.dimmed === true ? "dimmed" : ""
    }
  }

  function send(sock, obj) {
    sock.write(JSON.stringify(obj) + "\n")
    sock.flush()
  }

  function handle(sock, line) {
    var req
    try {
      req = JSON.parse(line)
    } catch (e) {
      send(sock, { ok: false, error: "bad-json" })
      return
    }
    if (typeof req !== "object" || req === null || Array.isArray(req)) {
      send(sock, { ok: false, error: "bad-json" })
      return
    }
    var id = String(req.id || "")
    try {
      if (req.op === "watch") {
        var state = JSON.stringify(widgetState(id))
        sock.watchId = id
        sock.lastSent = state
        if (watchers.indexOf(sock) === -1) watchers = watchers.concat([sock])
        sock.write(state + "\n")
        sock.flush()
      } else if (req.op === "click") {
        send(sock, click(id, String(req.button || "left"), req.x, String(req.monitor || "")))
      } else if (req.op === "scroll") {
        var btn = findButton(widget(id, ""))
        if (btn && typeof btn.wheelMoved === "function") {
          btn.wheelMoved(Number(req.delta) || 0)
          send(sock, { ok: true })
        } else {
          send(sock, { ok: false, error: "no-target" })
        }
      } else if (req.op === "tooltip") {
        send(sock, { tooltip: widgetState(id).tooltip })
      } else {
        send(sock, { ok: false, error: "unknown-op" })
      }
    } catch (e) {
      console.warn("oalc bridge: " + req.op + " failed: " + e)
      send(sock, { ok: false, error: "internal" })
    }
  }

  function click(id, buttonName, x, monitor) {
    var item = widget(id, monitor)
    if (!item) return { ok: false, error: "unknown" }
    // Off Hyprland, overlays and keyboard-summoned panels open on this screen.
    if (monitor) Commons.Style.oalcLastScreen = monitor
    if (typeof x === "number" && isFinite(x)) anchorAt(item, x)
    var code = buttonName === "right" ? Qt.RightButton : buttonName === "middle" ? Qt.MiddleButton : Qt.LeftButton
    var btn = findButton(item)
    if (btn) {
      btn.triggerPress(code)
      return { ok: true }
    }
    if (typeof item.toggle === "function") {
      item.toggle()
      return { ok: true }
    }
    return { ok: false, error: "no-target" }
  }

  Component {
    id: proxyComponent
    Item { }
  }

  function proxyFor(win) {
    for (var i = 0; i < proxies.length; i++) {
      if (proxies[i].window === win && proxies[i].item) return proxies[i].item
    }
    var item = proxyComponent.createObject(win.contentItem)
    // Drop this window's stale entry and any entry left behind by a window
    // that's since been destroyed.
    proxies = proxies.filter(function(p) { return p.window && p.window !== win }).concat([{ window: win, item: item }])
    return item
  }

  // Panels anchor to an item in the ghost bar, which sits where Omarchy's
  // layout put the widget, not where the Waybar module is. Move a proxy item
  // to the clicked x and point the widget's panels at it. The proxy is not
  // reset between clicks: it intentionally stays at the last clicked x until
  // the widget is clicked again.
  function anchorAt(item, x) {
    var win = item.QsWindow ? item.QsWindow.window : null
    if (!win || !win.contentItem) return
    var proxy = proxyFor(win)
    var origin = item.mapToItem(win.contentItem, 0, 0)
    proxy.width = Math.max(1, item.width)
    proxy.height = Math.max(1, item.height)
    proxy.x = Math.round(x - proxy.width / 2)
    proxy.y = origin.y
    retarget(item, item, proxy, 0, [])
  }

  function inside(target, item, proxy) {
    if (target === proxy) return true
    for (var p = target; p; p = p.parent) {
      if (p === item) return true
    }
    return false
  }

  // Panels hang off the widget as children, non-visual `data`, or a Loader's
  // `item`. Only anchors that point into the widget itself are moved, so
  // tooltips inside a panel keep their own anchors.
  function retarget(obj, item, proxy, depth, seen) {
    if (!obj || typeof obj !== "object") return
    if (depth > 8 || seen.indexOf(obj) !== -1) return
    seen.push(obj)
    if (obj !== proxy && ("anchorItem" in obj) && obj.anchorItem && inside(obj.anchorItem, item, proxy)) {
      try {
        obj.anchorItem = proxy
      } catch (e) {
      }
    }
    var next = []
    var kids = obj.children || []
    for (var i = 0; i < kids.length; i++) next.push(kids[i])
    var data = obj.data || []
    for (var j = 0; j < data.length; j++) next.push(data[j])
    if (obj.item) next.push(obj.item)
    for (var k = 0; k < next.length; k++) retarget(next[k], item, proxy, depth + 1, seen)
  }

  function pushChanges() {
    var alive = []
    var states = ({})
    for (var i = 0; i < watchers.length; i++) {
      var sock = watchers[i]
      if (!sock || sock.connected !== true) continue
      alive.push(sock)
      try {
        var id = sock.watchId
        if (!(id in states)) states[id] = JSON.stringify(widgetState(id))
        if (sock.lastSent !== states[id]) {
          sock.lastSent = states[id]
          sock.write(states[id] + "\n")
          sock.flush()
        }
      } catch (e) {
        console.warn("oalc bridge: push to " + sock.watchId + " failed: " + e)
      }
    }
    if (alive.length !== watchers.length) watchers = alive
  }

  function grabFrames() {
    var done = ({})
    var slots = root.bar.moduleSlots || []
    for (var i = 0; i < slots.length; i++) {
      var slot = slots[i]
      if (!slot || !slot.activeItem || !slot.entry || slot.entry.oalcRender !== "pixel") continue
      // const, not var: each iteration needs its own binding, since
      // grabToImage's callback captures it and runs later.
      const name = slot.moduleName
      if (done[name]) continue
      done[name] = true
      // A start time, not a bool: if the callback never fires (grabToImage
      // returns false for a hidden window, e.g. mid screen-remap, or the
      // item is destroyed first), the module isn't skipped forever.
      var since = root.frameInFlight[name]
      if (since && Date.now() - since < 1000) continue
      var item = slot.activeItem
      if (item.width < 1 || item.height < 1) continue
      var scale = Number(slot.entry.oalcScale) || 1
      const path = root.runtimeDir + "/" + name + ".png"
      root.frameInFlight[name] = Date.now()
      var grabbed = item.grabToImage(function(result) {
        delete root.frameInFlight[name]
        result.saveToFile(path)
      }, Qt.size(Math.ceil(item.width * scale), Math.ceil(item.height * scale)))
      if (!grabbed) delete root.frameInFlight[name]
    }
  }

  SocketServer {
    active: root.enabled
    path: root.runtimeDir + "/bridge.sock"
    handler: Socket {
      id: conn
      property string watchId: ""
      property string lastSent: ""
      parser: SplitParser {
        onRead: function(line) { root.handle(conn, line) }
      }
    }
  }

  Timer {
    interval: 200
    repeat: true
    running: root.enabled && root.watchers.length > 0
    onTriggered: root.pushChanges()
  }

  Timer {
    interval: root.frameMs
    repeat: true
    running: root.enabled
    onTriggered: root.grabFrames()
  }

  IpcHandler {
    target: "oalc.bridge"
    enabled: root.enabled

    function stateOf(id: string): string { return JSON.stringify(root.widgetState(id)) }
    function click(id: string, button: string): string { return JSON.stringify(root.click(id, button, undefined, "")) }
  }
}
