// Waybar CFFI module that shows an Omarchy bar widget rendered by the alc
// ghost host. The host writes the widget's current frame to a PNG; this module
// polls its mtime, shows new frames at their exact size, and forwards clicks and
// tooltip queries to the host's alc.bridge IPC target.
//
// Waybar config:
//   "cffi/omacat": {
//     "module_path": "/path/to/alc_waybar.so",
//     "id": "io.github.joejoeflyn.omacat",
//     "png": "/run/user/1000/alc/io.github.joejoeflyn.omacat.png",
//     "bridge": "timeout 1 qs ipc -n -p /path/to/shell call alc.bridge",
//     "interval-ms": 50,
//     "crop-width": 36, "crop-height": 36   // optional: center-crop, never rescale
//   }

#include <gtk/gtk.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "waybar_cffi_module.h"

const size_t wbcffi_version = 2;

typedef struct {
  GtkWidget *box;
  GtkWidget *image;
  char *id;
  char *png;
  char *bridge;
  int crop_width;
  int crop_height;
  struct timespec shown_mtime;
  guint timer;
  char *tooltip;
  gint64 tooltip_at;
} Module;

// ABI v2 passes every config value as JSON from Json::Value::toStyledString(),
// which appends a newline. Unquote plain strings; leave numbers and anything
// else as-is.
static char *json_value(const char *raw) {
  g_autofree char *trimmed = g_strstrip(g_strdup(raw));
  const char *value = trimmed;
  size_t len = strlen(value);
  if (len < 2 || value[0] != '"' || value[len - 1] != '"') return g_strdup(value);
  GString *out = g_string_new(NULL);
  for (size_t i = 1; i < len - 1; i++) {
    char c = value[i];
    if (c == '\\' && i + 1 < len - 1) {
      c = value[++i];
      if (c == 'n') c = '\n';
      else if (c == 't') c = '\t';
    }
    g_string_append_c(out, c);
  }
  return g_string_free(out, FALSE);
}

// Center-crop to at most width x height (0 = keep). Cropping instead of
// scaling keeps pixel art crisp when the host renders at 2x.
static GdkPixbuf *crop(GdkPixbuf *src, int width, int height) {
  int w = gdk_pixbuf_get_width(src), h = gdk_pixbuf_get_height(src);
  int cw = width > 0 && width < w ? width : w;
  int ch = height > 0 && height < h ? height : h;
  return gdk_pixbuf_new_subpixbuf(src, (w - cw) / 2, (h - ch) / 2, cw, ch);
}

static gboolean refresh(gpointer data) {
  Module *m = data;
  struct stat st;
  if (stat(m->png, &st) != 0) return G_SOURCE_CONTINUE;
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

static gboolean on_press(GtkWidget *widget, GdkEventButton *event, gpointer data) {
  (void)widget;
  Module *m = data;
  const char *button = event->button == 3 ? "right" : event->button == 2 ? "middle" : "left";
  gchar *cmd = g_strdup_printf("%s click %s %s", m->bridge, m->id, button);
  g_spawn_command_line_async(cmd, NULL);
  g_free(cmd);
  return TRUE;
}

// GTK asks on every pointer motion; ask the host at most once a second.
static gboolean on_tooltip(GtkWidget *widget, gint x, gint y, gboolean keyboard, GtkTooltip *tooltip,
                           gpointer data) {
  (void)widget, (void)x, (void)y, (void)keyboard;
  Module *m = data;
  gint64 now = g_get_monotonic_time();
  if (!m->tooltip || now - m->tooltip_at > G_USEC_PER_SEC) {
    gchar *cmd = g_strdup_printf("%s tooltip %s", m->bridge, m->id);
    gchar *out = NULL;
    if (g_spawn_command_line_sync(cmd, &out, NULL, NULL, NULL) && out) {
      g_free(m->tooltip);
      m->tooltip = g_strdup(g_strstrip(out));
      m->tooltip_at = now;
    }
    g_free(out);
    g_free(cmd);
  }
  if (!m->tooltip || !*m->tooltip) return FALSE;
  gtk_tooltip_set_text(tooltip, m->tooltip);
  return TRUE;
}

static void module_free(Module *m) {
  g_free(m->id);
  g_free(m->png);
  g_free(m->bridge);
  g_free(m->tooltip);
  g_free(m);
}

void *wbcffi_init(const wbcffi_init_info *info, const wbcffi_config_entry *config, size_t config_len) {
  Module *m = g_new0(Module, 1);
  guint interval_ms = 50;
  for (size_t i = 0; i < config_len; i++) {
    char *value = json_value(config[i].value);
    if (strcmp(config[i].key, "id") == 0) m->id = value;
    else if (strcmp(config[i].key, "png") == 0) m->png = value;
    else if (strcmp(config[i].key, "bridge") == 0) m->bridge = value;
    else {
      if (strcmp(config[i].key, "interval-ms") == 0) interval_ms = (guint)MAX(10, atoi(value));
      else if (strcmp(config[i].key, "crop-width") == 0) m->crop_width = atoi(value);
      else if (strcmp(config[i].key, "crop-height") == 0) m->crop_height = atoi(value);
      g_free(value);
    }
  }
  if (!m->id || !m->png || !m->bridge) {
    g_printerr("alc_waybar: config needs \"id\", \"png\" and \"bridge\"\n");
    module_free(m);
    return NULL;
  }

  m->box = gtk_event_box_new();
  m->image = gtk_image_new();
  gtk_container_add(GTK_CONTAINER(m->box), m->image);
  gtk_container_add(info->get_root_widget(info->obj), m->box);
  gtk_widget_set_has_tooltip(m->box, TRUE);
  g_signal_connect(m->box, "button-press-event", G_CALLBACK(on_press), m);
  g_signal_connect(m->box, "query-tooltip", G_CALLBACK(on_tooltip), m);
  gtk_widget_show_all(m->box);

  refresh(m);
  m->timer = g_timeout_add(interval_ms, refresh, m);
  return m;
}

void wbcffi_deinit(void *instance) {
  Module *m = instance;
  if (m->timer) g_source_remove(m->timer);
  module_free(m);
}
