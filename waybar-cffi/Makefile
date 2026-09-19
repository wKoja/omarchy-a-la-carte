# oalc Waybar CFFI module. `make check` runs the config-parsing test.
CC ?= cc
CFLAGS ?= -O2 -g
override CFLAGS += -Wall -Wextra -Werror -fPIC
GTK_CFLAGS := $(shell pkg-config --cflags gtk+-3.0 gio-unix-2.0)
GTK_LIBS := $(shell pkg-config --libs gtk+-3.0 gio-unix-2.0)
GLIB_CFLAGS := $(shell pkg-config --cflags glib-2.0)
GLIB_LIBS := $(shell pkg-config --libs glib-2.0)

all: oalc_waybar.so

oalc_waybar.so: oalc_waybar.c config_value.c config_value.h waybar_cffi_module.h
	$(CC) $(CFLAGS) $(GTK_CFLAGS) -shared -o $@ oalc_waybar.c config_value.c $(LDFLAGS) $(GTK_LIBS)

test_config: test_config.c config_value.c config_value.h
	$(CC) $(CFLAGS) $(GLIB_CFLAGS) -o $@ test_config.c config_value.c $(LDFLAGS) $(GLIB_LIBS)

check: test_config
	./test_config

clean:
	rm -f oalc_waybar.so test_config

.PHONY: all check clean
