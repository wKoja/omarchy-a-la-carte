# oalc: build and install.
#   make                           build the host (build/host) and the Waybar module
#   make check                     Python tests, C test, patch check
#   make install PREFIX=~/.local   packaging: PREFIX=/usr DESTDIR=… SYSTEMD_USER_DIR=/usr/lib/systemd/user
#   make plasma / check-plasma     KDE Plasma widget: build (cmake) / QtTest suites
#   make install-plasma            install it (PLASMA_PREFIX=/usr, DESTDIR=…); Plasma loads it only from /usr
# Set OALC_OMARCHY_SRC to a checkout of the pinned Omarchy commit to build offline.
PREFIX ?= $(HOME)/.local
DESTDIR ?=
SYSTEMD_USER_DIR ?= $(PREFIX)/share/systemd/user
HOST_BUILD ?= build/host
LIBDIR := $(PREFIX)/lib/oalc
PLASMA_PREFIX ?= /usr
PLASMA_BUILD ?= build/plasma
SHAREDIR := $(PREFIX)/share/oalc

all: $(HOST_BUILD)/UPSTREAM module

$(HOST_BUILD)/UPSTREAM: host/UPSTREAM host/defaults/shell.json host/qml/OalcBridge.qml $(wildcard host/patches/*.patch) scripts/build-host
	scripts/build-host $(HOST_BUILD)

module:
	$(MAKE) -C waybar-cffi

check:
	uv run pytest -q
	$(MAKE) -C waybar-cffi check
	scripts/build-host --check

install: all
	install -d $(DESTDIR)$(PREFIX)/bin $(DESTDIR)$(LIBDIR)/python $(DESTDIR)$(SHAREDIR) \
		$(DESTDIR)$(SYSTEMD_USER_DIR) $(DESTDIR)$(PREFIX)/share/licenses/oalc
	rm -rf $(DESTDIR)$(LIBDIR)/python/oalc $(DESTDIR)$(LIBDIR)/shims $(DESTDIR)$(SHAREDIR)/host
	cp -r src/oalc $(DESTDIR)$(LIBDIR)/python/oalc
	find $(DESTDIR)$(LIBDIR)/python -name __pycache__ -prune -exec rm -rf {} +
	printf 'PREFIX = "%s"\n' '$(PREFIX)' > $(DESTDIR)$(LIBDIR)/python/oalc/_prefix.py
	sed 's|@PYTHONDIR@|$(LIBDIR)/python|' bin/oalc.in > $(DESTDIR)$(PREFIX)/bin/oalc
	chmod 755 $(DESTDIR)$(PREFIX)/bin/oalc
	cp -r $(HOST_BUILD) $(DESTDIR)$(SHAREDIR)/host
	ln -sfn ../../../lib/oalc/shims $(DESTDIR)$(SHAREDIR)/host/bin
	cp -r host/shims $(DESTDIR)$(LIBDIR)/shims
	scripts/link-fallbacks $(DESTDIR)$(LIBDIR)/shims src/oalc/data/omarchy-commands.txt
	install -m755 host/oalc-host $(DESTDIR)$(LIBDIR)/oalc-host
	install -m755 waybar-cffi/oalc_waybar.so $(DESTDIR)$(LIBDIR)/oalc_waybar.so.new
	mv -f $(DESTDIR)$(LIBDIR)/oalc_waybar.so.new $(DESTDIR)$(LIBDIR)/oalc_waybar.so
	sed 's|@LIBDIR@|$(LIBDIR)|;s|@BINDIR@|$(PREFIX)/bin|' host/oalc-host.service.in > $(DESTDIR)$(SYSTEMD_USER_DIR)/oalc-host.service
	install -m644 LICENSE $(DESTDIR)$(PREFIX)/share/licenses/oalc/LICENSE
	install -m644 $(HOST_BUILD)/LICENSE $(DESTDIR)$(PREFIX)/share/licenses/oalc/LICENSE.omarchy

uninstall:
	rm -rf $(DESTDIR)$(LIBDIR) $(DESTDIR)$(SHAREDIR) $(DESTDIR)$(PREFIX)/share/licenses/oalc
	rm -f $(DESTDIR)$(PREFIX)/bin/oalc $(DESTDIR)$(SYSTEMD_USER_DIR)/oalc-host.service

plasma:
	cmake -S plasma -B $(PLASMA_BUILD) -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=$(PLASMA_PREFIX)
	cmake --build $(PLASMA_BUILD)

check-plasma: plasma
	QT_QPA_PLATFORM=offscreen ctest --test-dir $(PLASMA_BUILD) --output-on-failure

install-plasma: plasma
	DESTDIR=$(DESTDIR) cmake --install $(PLASMA_BUILD)

uninstall-plasma:
	rm -rf $(DESTDIR)$(PLASMA_PREFIX)/lib/qt6/qml/oalc $(DESTDIR)$(PLASMA_PREFIX)/share/plasma/plasmoids/oalc.widget

clean:
	rm -rf build
	$(MAKE) -C waybar-cffi clean

.PHONY: all module check install uninstall clean plasma check-plasma install-plasma uninstall-plasma
