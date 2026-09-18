CFLAGS ?= -O2 -g
CFLAGS += -Wall -Wextra -fPIC $(shell pkg-config --cflags gtk+-3.0)
LDLIBS += $(shell pkg-config --libs gtk+-3.0)

alc_waybar.so: alc_waybar.c waybar_cffi_module.h
	$(CC) $(CFLAGS) -shared -o $@ $< $(LDLIBS)

clean:
	rm -f alc_waybar.so

.PHONY: clean
