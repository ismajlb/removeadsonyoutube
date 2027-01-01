#!/usr/bin/env python3
# Tray indicator for VPN Toggle.
#
# A SEPARATE process from the main app. The main app is GTK 4; the system-tray library
# (AppIndicator) needs GTK 3, and the two cannot share one process. So this small GTK 3
# helper owns the tray icon in the top bar.
#
# It is self-sufficient: it works out the state itself every POLL seconds, so it stays correct
# even when the main window is closed. It also watches ~/.cache/vpn-toggle/state, so when the
# app pushes a change (e.g. you flip Home tunnel) the icon updates instantly, without waiting
# for the next poll.
#
# State: "home" (Back To Home up) > "on" (on the home LAN, router reachable, Proton on) > "off".
import os, socket, subprocess, threading, gi
gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import Gtk, GLib, Gio, AyatanaAppIndicator3 as AppIndicator3

ICON_DIR = os.path.expanduser("~/.local/share/icons")   # vpn-on.svg, vpn-home.svg, vpn-off.svg
STATE = os.path.expanduser("~/.cache/vpn-toggle/state")  # the app writes here for instant feedback
APP = os.path.expanduser("~/.local/bin/vpn-toggle.py")
ROUTER = os.environ.get("VPN_ROUTER", "admin@192.168.88.1")
HOME_TUNNEL = os.environ.get("VPN_HOME_TUNNEL", "bth-home")
POLL = 15   # seconds between the tray's own checks
ICONS = {"on": "vpn-on", "home": "vpn-home", "off": "vpn-off"}
LABELS = {"on": "Proton VPN on", "home": "Home tunnel on (reaching home)",
          "off": "VPN off, or router unreachable"}


def home_up():
    try:
        r = subprocess.run(["nmcli", "-t", "-f", "NAME,ACTIVE", "connection", "show"],
                           capture_output=True, text=True, timeout=5)
        for line in r.stdout.splitlines():
            name, _, active = line.rpartition(":")
            if name.replace("\\:", ":") == HOME_TUNNEL:
                return active == "yes"
    except OSError:
        pass
    return False


def router_reachable(timeout=2):
    host = ROUTER.split("@")[-1].split(":")[0]
    try:
        socket.create_connection((host, 22), timeout=timeout).close()
        return True
    except OSError:
        return False


def proton_on():
    # One quick SSH read: is the Proton "VPN" routing rule enabled? (Only reached when on the home LAN.)
    try:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=4", ROUTER,
                            ':put [:len [/routing rule find where comment="VPN" and disabled=no]]'],
                           capture_output=True, text=True, timeout=10)
        return r.returncode == 0 and r.stdout.strip() not in ("", "0")
    except OSError:
        return False


def compute_state():
    if home_up():
        return "home"
    if router_reachable() and proton_on():
        return "on"
    return "off"


def file_state():
    try:
        with open(STATE) as f:
            v = f.read().strip()
        return v if v in ICONS else None
    except OSError:
        return None


class Tray:
    def __init__(self):
        self.ind = AppIndicator3.Indicator.new(
            "vpn-toggle", "vpn-off", AppIndicator3.IndicatorCategory.SYSTEM_SERVICES)
        self.ind.set_icon_theme_path(ICON_DIR)
        self.ind.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self.state = None

        menu = Gtk.Menu()
        self.status_item = Gtk.MenuItem(label="…")
        self.status_item.set_sensitive(False)
        open_item = Gtk.MenuItem(label="Open VPN Toggle")
        open_item.connect("activate", self.open_app)
        quit_item = Gtk.MenuItem(label="Hide tray icon")
        quit_item.connect("activate", lambda *_: Gtk.main_quit())
        for it in (self.status_item, Gtk.SeparatorMenuItem(), open_item, quit_item):
            menu.append(it)
        menu.show_all()
        self.ind.set_menu(menu)
        self.ind.set_secondary_activate_target(open_item)

        # Instant push from the app: watch the state file.
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        self.mon = Gio.File.new_for_path(STATE).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.mon.connect("changed", self.on_file_change)

        # The tray's own check, so it is correct even with the app closed.
        self.poll()
        GLib.timeout_add_seconds(POLL, self.poll)

    def on_file_change(self, *_):
        st = file_state()
        if st:
            self.set_state(st)      # immediate feedback; the next poll will confirm it
        return False

    def poll(self):
        threading.Thread(target=self._poll_work, daemon=True).start()
        return True

    def _poll_work(self):
        st = compute_state()
        GLib.idle_add(self.set_state, st)

    def set_state(self, st):
        if st == self.state:
            return False
        self.state = st
        self.ind.set_icon_full(ICONS.get(st, "vpn-off"), LABELS.get(st, "VPN"))
        self.ind.set_title(LABELS.get(st, "VPN"))
        self.status_item.set_label(LABELS.get(st, "VPN"))
        return False

    def open_app(self, *_):
        try:
            subprocess.Popen(["python3", APP], start_new_session=True)
        except OSError:
            pass


if __name__ == "__main__":
    Tray()
    Gtk.main()
