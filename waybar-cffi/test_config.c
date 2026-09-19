// Unit test for config_value.c: `make check`.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "config_value.h"

static int failures = 0;

static void expect(const char *what, char *got, const char *want) {
  if ((got == NULL) != (want == NULL) || (got && strcmp(got, want) != 0)) {
    fprintf(stderr, "FAIL %s: got [%s], want [%s]\n", what, got ? got : "(null)", want ? want : "(null)");
    failures++;
  }
  g_free(got);
}

int main(void) {
  expect("string with trailing newline", oalc_config_value("\"io.github.x\"\n"), "io.github.x");
  expect("number", oalc_config_value("36\n"), "36");
  expect("escapes", oalc_config_value("\"a\\\"b\\\\c\"\n"), "a\"b\\c");
  expect("unterminated stays raw", oalc_config_value("\"abc\n"), "\"abc");
  expect("tooltip", oalc_json_string("{\"tooltip\":\"CPU 5%\"}", "tooltip"), "CPU 5%");
  expect("escaped tooltip", oalc_json_string("{\"tooltip\":\"a\\nb \\u00e9\"}", "tooltip"), "a\nb \xc3\xa9");
  expect("surrogate pair", oalc_json_string("{\"tooltip\":\"\\ud83d\\ude00\"}", "tooltip"), "\xf0\x9f\x98\x80");
  expect("lone surrogate", oalc_json_string("{\"tooltip\":\"\\ud800x\"}", "tooltip"), "\xef\xbf\xbdx");
  expect("spaces around colon", oalc_json_string("{\"ok\": true, \"tooltip\" : \"x\"}", "tooltip"), "x");
  expect("missing key", oalc_json_string("{\"ok\":true}", "tooltip"), NULL);
  expect("non-string value", oalc_json_string("{\"tooltip\":3}", "tooltip"), NULL);
  if (failures) return 1;
  puts("config_value: all passed");
  return 0;
}
