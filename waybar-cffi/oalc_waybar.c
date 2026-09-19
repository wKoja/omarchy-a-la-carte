// Waybar CFFI module that shows an Omarchy bar widget rendered by the oalc
// host (the pixel route). The host grabs the widget into
// $XDG_RUNTIME_DIR/oalc/<id>.png every few ms; this module polls the file's
// mtime, shows new frames at their exact size (center-cropped, never scaled),
// and sends clicks, scrolls and tooltip queries to the host's bridge socket.
//
// Waybar config (written by `oalc install`):
//   "cffi/oalc-omacat": {
//     "module_path": "/usr/lib/oalc/oalc_waybar.so",
//     "id": "io.github.joejoeflyn.omacat",
//     "crop-width": 36, "crop-height": 36,   // optional; absent or 0 = keep
//     "interval-ms": 33,                     // optional frame poll interval
//     "runtime-dir": "/run/user/1000/oalc"   // optional; default $XDG_RUNTIME_DIR/oalc
//   }

#include <gio/gio.h>
#include <gio/gunixsocketaddress.h>
#include <gtk/gtk.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "config_value.h"
#include "waybar_cffi_module.h"

const size_t wbcffi_version = 2;

// A frame older than this means the host stopped rendering.
#define STALE_USEC (3 * G_USEC_PER_SEC)
// One wheel notch in Qt angleDelta units.
#define WHEEL_STEP 120

typedef struct {
  GtkWidget *root;
  GtkWidget *box;
  GtkWidget *image;
  char *id;
  char *png;
  char *socket_path;
  int crop_width;
  int crop_height;
  struct timespec shown_mtime;
  gboolean down;
  guint timer;
  char *tooltip;
  gint64 tooltip_at;
} Module;

// Center-crop to at most width x height (0 = keep). Cropping instead of
// scaling keeps pixel art crisp when the host renders at 2x.
static GdkPixbuf *crop(GdkPixbuf *src, int width, int height) {
  int w = gdk_pixbuf_get_width(src), h = gdk_pixbuf_get_height(src);
  int cw = width > 0 && width < w ? width : w;
  int ch = height > 0 && height < h ? height : h;
  return gdk_pixbuf_new_subpixbuf(src, (w - cw) / 2, (h - ch) / 2, cw, ch);
}

static void set_down(Module *m, gboolean down) {
  if (m->down == down) return;
  m->down = down;
  GtkStyleContext *style = gtk_widget_get_style_context(m->root);
  if (down)
    gtk_style_context_add_class(style, "oalc-down");
  else
    gtk_style_context_remove_class(style, "oalc-down");
}

static gboolean refresh(gpointer data) {
  Module *m = data;
  struct stat st;
  if (stat(m->png, &st) != 0) {
    set_down(m, TRUE);
    return G_SOURCE_CONTINUE;
  }
  gint64 written = (gint64)st.st_mtim.tv_sec * G_USEC_PER_SEC + st.st_mtim.tv_nsec / 1000;
  set_down(m, g_get_real_time() - written > STALE_USEC);
  if (st.st_mtim.tv_sec == m->shown_mtime.tv_sec && st.st_mtim.tv_nsec == m->shown_mtime.tv_nsec)
    return G_SOURCE_CONTINUE;

  // The host rewrites the file in place, so a read can catch it half-written.
  // gdk-pixbuf rejects truncated PNGs; keep the current frame and retry.
  GdkPixbuf *pixbuf = gdk_pixbuf_new_from_file(m->png, NULL);
  if (!pixbuf) return G_SOURCE_CONTINUE;
  m->shown_mtime = st.st_mtim;
  GdkPixbuf *shown = crop(pixbuf, m->crop_width, m->crop_height);
  gtk_image_set_from_pixbuf(GTK_IMAGE(m->image), shown);
  g_object_unref(shown);
  g_object_unref(pixbuf);
  return G_SOURCE_CONTINUE;
}

// Connects to the bridge socket and writes one request line. Returns the
// connection (still open, ref owned by the caller) on a successful write,
// NULL otherwise. The 1s client timeout bounds a wedged host's connect.
static GSocketConnection *bridge_write(Module *m, const char *request) {
  g_autoptr(GSocketClient) client = g_socket_client_new();
  g_socket_client_set_timeout(client, 1);
  g_autoptr(GSocketAddress) address = g_unix_socket_address_new(m->socket_path);
  GSocketConnection *conn = g_socket_client_connect(client, G_SOCKET_CONNECTABLE(address), NULL, NULL);
  if (!conn) return NULL;
  g_autofree char *line = g_strconcat(request, "\n", NULL);
  GOutputStream *out = g_io_stream_get_output_stream(G_IO_STREAM(conn));
  if (!g_output_stream_write_all(out, line, strlen(line), NULL, NULL, NULL)) {
    g_object_unref(conn);
    return NULL;
  }
  return conn;
}

// Fire-and-forget: writes the request and returns without reading a reply,
// so clicks and scrolls can't block the GTK main thread on a wedged host.
static void bridge_send(Module *m, const char *request) {
  GSocketConnection *conn = bridge_write(m, request);
  if (conn) g_object_unref(conn);
}

// One request line to the host, its reply line back; NULL on any failure.
// Only on_tooltip uses this, since it needs the reply text.
static char *bridge_request(Module *m, const char *request) {
  GSocketConnection *conn = bridge_write(m, request);
  if (!conn) return NULL;
  GDataInputStream *in = g_data_input_stream_new(g_io_stream_get_input_stream(G_IO_STREAM(conn)));
  char *reply = g_data_input_stream_read_line_utf8(in, NULL, NULL, NULL);
  g_object_unref(in);
  g_object_unref(conn);
  return reply;
}

static gboolean on_press(GtkWidget *widget, GdkEventButton *event, gpointer data) {
  (void)widget;
  Module *m = data;
  if (event->type != GDK_BUTTON_PRESS || m->down) return TRUE;
  const char *button = event->button == 3 ? "right" : event->button == 2 ? "middle" : "left";
  g_autofree char *request = g_strdup_printf("{\"op\":\"click\",\"id\":\"%s\",\"button\":\"%s\",\"x\":%d}", m->id,
                                             button, (int)event->x_root);
  bridge_send(m, request);
  return TRUE;
}

static gboolean on_scroll(GtkWidget *widget, GdkEventScroll *event, gpointer data) {
  (void)widget;
  Module *m = data;
  int delta = 0;
  if (event->direction == GDK_SCROLL_UP)
    delta = WHEEL_STEP;
  else if (event->direction == GDK_SCROLL_DOWN)
    delta = -WHEEL_STEP;
  else if (event->direction == GDK_SCROLL_SMOOTH)
    delta = event->delta_y < 0 ? WHEEL_STEP : event->delta_y > 0 ? -WHEEL_STEP : 0;
  if (!delta || m->down) return TRUE;
  g_autofree char *request = g_strdup_printf("{\"op\":\"scroll\",\"id\":\"%s\",\"delta\":%d}", m->id, delta);
  bridge_send(m, request);
  return TRUE;
}

// GTK asks on every pointer motion; ask the host at most once a second.
static gboolean on_tooltip(GtkWidget *widget, gint x, gint y, gboolean keyboard, GtkTooltip *tooltip,
                           gpointer data) {
  (void)widget, (void)x, (void)y, (void)keyboard;
  Module *m = data;
  if (m->down) return FALSE;
  gint64 now = g_get_monotonic_time();
  if (!m->tooltip_at || now - m->tooltip_at > G_USEC_PER_SEC) {
    g_autofree char *request = g_strdup_printf("{\"op\":\"tooltip\",\"id\":\"%s\"}", m->id);
    g_autofree char *reply = bridge_request(m, request);
    g_free(m->tooltip);
    m->tooltip = reply ? oalc_json_string(reply, "tooltip") : NULL;
    m->tooltip_at = now;
  }
  if (!m->tooltip || !*m->tooltip) return FALSE;
  gtk_tooltip_set_text(tooltip, m->tooltip);
  return TRUE;
}

static void module_free(Module *m) {
  g_free(m->id);
  g_free(m->png);
  g_free(m->socket_path);
  g_free(m->tooltip);
  g_free(m);
}

void *wbcffi_init(const wbcffi_init_info *info, const wbcffi_config_entry *config, size_t config_len) {
  Module *m = g_new0(Module, 1);
  guint interval_ms = 33;
  g_autofree char *runtime_dir = g_build_filename(g_get_user_runtime_dir(), "oalc", NULL);
  for (size_t i = 0; i < config_len; i++) {
    g_autofree char *value = oalc_config_value(config[i].value);
    if (strcmp(config[i].key, "id") == 0) {
      g_free(m->id);
      m->id = g_strdup(value);
    } else if (strcmp(config[i].key, "runtime-dir") == 0) {
      g_free(runtime_dir);
      runtime_dir = g_strdup(value);
    } else if (strcmp(config[i].key, "interval-ms") == 0) {
      interval_ms = (guint)MAX(10, atoi(value));
    } else if (strcmp(config[i].key, "crop-width") == 0) {
      m->crop_width = atoi(value);
    } else if (strcmp(config[i].key, "crop-height") == 0) {
      m->crop_height = atoi(value);
    }
  }
  // The id goes into JSON requests unescaped; plugin ids never need escaping.
  if (!m->id || !*m->id || strpbrk(m->id, "\"\\")) {
    g_printerr("oalc_waybar: config needs a plain \"id\" (the plugin id)\n");
    module_free(m);
    return NULL;
  }
  g_autofree char *png_name = g_strconcat(m->id, ".png", NULL);
  m->png = g_build_filename(runtime_dir, png_name, NULL);
  m->socket_path = g_build_filename(runtime_dir, "bridge.sock", NULL);

  m->root = GTK_WIDGET(info->get_root_widget(info->obj));
  // A constant `oalc` class so a user's style.css and oalc.css can style every
  // oalc module (text and pixel) alike with `.oalc`.
  gtk_style_context_add_class(gtk_widget_get_style_context(m->root), "oalc");
  m->box = gtk_event_box_new();
  m->image = gtk_image_new();
  gtk_container_add(GTK_CONTAINER(m->box), m->image);
  gtk_container_add(GTK_CONTAINER(m->root), m->box);
  gtk_widget_add_events(m->box, GDK_SCROLL_MASK | GDK_SMOOTH_SCROLL_MASK);
  gtk_widget_set_has_tooltip(m->box, TRUE);
  g_signal_connect(m->box, "button-press-event", G_CALLBACK(on_press), m);
  g_signal_connect(m->box, "scroll-event", G_CALLBACK(on_scroll), m);
  g_signal_connect(m->box, "query-tooltip", G_CALLBACK(on_tooltip), m);
  gtk_widget_show_all(m->box);

  refresh(m);
  m->timer = g_timeout_add(interval_ms, refresh, m);
  return m;
}

void wbcffi_deinit(void *instance) {
  Module *m = instance;
  if (m->timer) g_source_remove(m->timer);
  // A late GTK event delivered during teardown must not dereference freed m.
  g_signal_handlers_disconnect_by_data(m->box, m);
  module_free(m);
}
