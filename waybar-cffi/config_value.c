#include "config_value.h"

#include <string.h>

// Four hex digits at *p, advancing past them; G_MAXUINT32 when malformed.
static gunichar parse_hex4(const char **p) {
  gunichar value = 0;
  for (int i = 0; i < 4; i++) {
    int digit = g_ascii_xdigit_value((*p)[i]);
    if (digit < 0) return G_MAXUINT32;
    value = value * 16 + (gunichar)digit;
  }
  *p += 4;
  return value;
}

// Decodes a JSON string body that starts just after the opening quote.
// Returns NULL when it's unterminated or malformed.
static char *decode_string(const char *p) {
  GString *out = g_string_new(NULL);
  while (*p && *p != '"') {
    char c = *p++;
    if (c != '\\') {
      g_string_append_c(out, c);
      continue;
    }
    char e = *p ? *p++ : '\0';
    switch (e) {
      case 'n': g_string_append_c(out, '\n'); break;
      case 't': g_string_append_c(out, '\t'); break;
      case 'r': g_string_append_c(out, '\r'); break;
      case 'b': g_string_append_c(out, '\b'); break;
      case 'f': g_string_append_c(out, '\f'); break;
      case 'u': {
        gunichar ch = parse_hex4(&p);
        if (ch == G_MAXUINT32) goto fail;
        // A UTF-16 surrogate pair encodes one character outside the BMP.
        if (ch >= 0xD800 && ch <= 0xDBFF && p[0] == '\\' && p[1] == 'u') {
          const char *low_at = p + 2;
          gunichar low = parse_hex4(&low_at);
          if (low >= 0xDC00 && low <= 0xDFFF) {
            ch = 0x10000 + ((ch - 0xD800) << 10) + (low - 0xDC00);
            p = low_at;
          }
        }
        // An unpaired/lone surrogate has no valid UTF-8 encoding; substitute
        // the replacement character rather than emit invalid UTF-8.
        if (ch >= 0xD800 && ch <= 0xDFFF) ch = 0xFFFD;
        g_string_append_unichar(out, ch);
        break;
      }
      case '\0': goto fail;
      default: g_string_append_c(out, e); break;  // \" \\ \/
    }
  }
  if (*p != '"') goto fail;
  return g_string_free(out, FALSE);
fail:
  g_string_free(out, TRUE);
  return NULL;
}

char *oalc_config_value(const char *raw) {
  g_autofree char *trimmed = g_strstrip(g_strdup(raw ? raw : ""));
  size_t len = strlen(trimmed);
  if (len < 2 || trimmed[0] != '"' || trimmed[len - 1] != '"') return g_strdup(trimmed);
  char *value = decode_string(trimmed + 1);
  return value ? value : g_strdup(trimmed);
}

char *oalc_json_string(const char *json, const char *key) {
  if (!json || !key) return NULL;
  g_autofree char *needle = g_strdup_printf("\"%s\"", key);
  for (const char *p = strstr(json, needle); p; p = strstr(p + 1, needle)) {
    const char *q = p + strlen(needle);
    while (*q == ' ' || *q == '\t') q++;
    if (*q != ':') continue;
    q++;
    while (*q == ' ' || *q == '\t') q++;
    return *q == '"' ? decode_string(q + 1) : NULL;
  }
  return NULL;
}
