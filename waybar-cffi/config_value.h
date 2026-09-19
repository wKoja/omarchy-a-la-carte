#pragma once
// Parsing helpers for the oalc Waybar module, kept apart from GTK so a small
// test binary can exercise them.
#include <glib.h>

// Waybar CFFI ABI v2 passes each config value as JSON from
// Json::Value::toStyledString(), which appends a newline. Returns the value
// trimmed and, for strings, unquoted and unescaped. Free with g_free.
char *oalc_config_value(const char *raw);

// The string value of "key" in a one-line JSON object such as
// {"tooltip":"CPU 5%"}; NULL when absent or not a string. Free with g_free.
char *oalc_json_string(const char *json, const char *key);
