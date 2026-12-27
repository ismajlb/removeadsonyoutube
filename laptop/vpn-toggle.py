#!/usr/bin/env python3
# VPN Toggle for MikroTik (Proton)
#  - ON/OFF switch
#  - server list: profiles on the MikroTik + every WireGuard .conf in ~/Documents/mikrotik
#    (a new server is imported automatically when you pick it)
#  - Delete: removes the profile from the MikroTik and moves the .conf to ~/Documents/mikrotik/removed
import gi, os, re, shutil, subprocess, threading, json, urllib.request
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib

ROUTER = os.environ.get("VPN_ROUTER", "admin@192.168.88.1")
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", ROUTER]
CONF_DIR = os.path.expanduser("~/Documents/mikrotik")
REMOVED_DIR = os.path.join(CONF_DIR, "removed")
ADD_SCRIPT = os.path.expanduser("~/.local/bin/add-vpn-profile.sh")
DESKTOP = os.path.expanduser("~/.local/share/applications/vpn-toggle.desktop")
ICON_ON = os.path.expanduser("~/.local/share/icons/vpn-on.svg")
ICON_OFF = os.path.expanduser("~/.local/share/icons/vpn-off.svg")
AUTO_REFRESH = 15   # seconds; 0 = manual refresh only

# One SSH call returns: profiles (P:), peer public keys (K:), the active profile (A:)
# and the state of the "VPN" rule (R:true = disabled, R:false = enabled)
STATUS_CMD = (
    ':foreach i in=[/interface wireguard find where name~"^proton-"] do={'
    ':put ("P:" . [/interface wireguard get $i name])}; '
    ':foreach p in=[/interface wireguard peers find where interface~"^proton-"] do={'
    ':put ("K:" . [/interface wireguard peers get $p interface] . " " . [/interface wireguard peers get $p public-key])}; '
    ':local a [/interface wireguard find where name~"^proton-" and disabled=no]; '
    ':if ([:len $a] = 0) do={:put "A:off"} else={'
    ':put ("A:" . [/interface wireguard get ($a->0) name])}; '
    ':put ("R:" . [/routing rule get [find comment="VPN"] disabled])'
)

NAMES = {"al": "Albania", "uk": "UK", "gb": "UK", "de": "Germany", "nl": "Netherlands",
         "ch": "Switzerland", "fr": "France", "it": "Italy", "us": "USA", "at": "Austria",
         "se": "Sweden", "ro": "Romania", "gr": "Greece", "mk": "North Macedonia", "rs": "Serbia",
         "es": "Spain", "pl": "Poland", "cz": "Czechia", "hu": "Hungary", "bg": "Bulgaria",
         "af": "Afghanistan", "ca": "Canada", "jp": "Japan", "au": "Australia", "be": "Belgium",
         "dk": "Denmark", "no": "Norway", "fi": "Finland", "ie": "Ireland", "pt": "Portugal",
         "hr": "Croatia", "si": "Slovenia", "tr": "Turkey", "il": "Israel", "sg": "Singapore"}


def code_from_filename(fn):
    """wg-AL-12.conf -> al-12 ; Proton_..._Qyteti-AL-25.conf -> al-25 ; wg-CH.conf -> ch
    (same rule as vpn-import.sh)"""
    if not fn.lower().endswith(".conf"):
        return None
    n = re.sub(r" \(\d+\)$", "", fn[:-5])
    m = re.search(r"(?:^|[^A-Za-z])([A-Za-z]{2})[-_#]?(\d+)$", n)
    if m:
        return f"{m.group(1).lower()}-{m.group(2)}"
    m = re.match(r"^wg-([A-Za-z]{2,3})$", n)
    return m.group(1).lower() if m else None


def label_for_code(code):
    cc, _, num = code.partition("-")
    name = NAMES.get(cc, cc.upper())
    return f"{name} #{num}" if num else f"{name} ({cc.upper()})"


def read_conf(path):
    vals = {}
    try:
        with open(path) as f:
            for line in f:
                m = re.match(r"\s*(PrivateKey|PublicKey|Endpoint)\s*=\s*(\S+)", line)
                if m:
                    vals.setdefault(m.group(1), m.group(2))
    except OSError:
        return None
    return vals if {"PrivateKey", "PublicKey", "Endpoint"} <= vals.keys() else None


def scan_confs():
    """Every WireGuard .conf in ~/Documents/mikrotik -> {public_key: {path, code}}"""
    out = {}
    try:
        names = sorted(os.listdir(CONF_DIR))
    except OSError:
        return out
    for fn in names:
        code = code_from_filename(fn)
        path = os.path.join(CONF_DIR, fn)
        if not code or not os.path.isfile(path):
            continue
        vals = read_conf(path)
        if vals:
            out.setdefault(vals["PublicKey"], {"path": path, "code": code})
    return out


def set_dock_icon(on):
    want = "Icon=" + (ICON_ON if on else ICON_OFF)
    try:
        with open(DESKTOP) as f:
            lines = f.read().splitlines()
        new = [want if l.startswith("Icon=") else l for l in lines]
        if new != lines:
            with open(DESKTOP, "w") as f:
                f.write("\n".join(new) + "\n")
    except OSError:
        pass


def ssh(cmd):
    try:
        r = subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=25)
        return r.returncode, r.stdout.strip()
    except Exception as e:
        return 1, str(e)


def run_add(conf, code):
    try:
        r = subprocess.run([ADD_SCRIPT, conf, code], capture_output=True, text=True, timeout=60)
        lines = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]
        return r.returncode == 0, (lines[0] if lines else "")
    except Exception as e:
        return False, str(e)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="com.mali.vpntoggle")
        self.win = None
        self.busy = False
        self.entries = []       # [{label, profile (or None), conf (or None), code}]
        self.active = "off"
        self.confirm_delete = False

    def do_activate(self):
        if self.win:            # single instance
            self.win.present()
            return

        self.win = Gtk.ApplicationWindow(application=self, title="Proton VPN")
        self.win.set_default_size(380, 280)
        self.win.set_resizable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                      margin_top=24, margin_bottom=24, margin_start=24, margin_end=24)

        row = Gtk.Box(spacing=12)
        title = Gtk.Label(label="VPN (MikroTik)", xalign=0, hexpand=True)
        title.add_css_class("title-3")
        self.sw = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.sw_handler = self.sw.connect("state-set", self.on_toggle)
        row.append(title)
        row.append(self.sw)

        crow = Gtk.Box(spacing=12)
        crow.append(Gtk.Label(label="Server", xalign=0, hexpand=True))
        self.model = Gtk.StringList()
        self.dd = Gtk.DropDown(model=self.model)
        self.dd_handler = self.dd.connect("notify::selected", self.on_select)
        crow.append(self.dd)

        self.status = Gtk.Label(label="Checking...", xalign=0, wrap=True)
        self.ip = Gtk.Label(label="", xalign=0)
        self.ip.add_css_class("dim-label")

        brow = Gtk.Box(spacing=8, homogeneous=True)
        self.btn = Gtk.Button(label="Refresh")
        self.btn.connect("clicked", lambda *_: self.refresh())
        self.del_btn = Gtk.Button(label="Delete")
        self.del_btn.connect("clicked", self.on_delete)
        self.dir_btn = Gtk.Button(label="Folder")
        self.dir_btn.connect("clicked", lambda *_: subprocess.Popen(["xdg-open", CONF_DIR]))
        for b in (self.btn, self.del_btn, self.dir_btn):
            brow.append(b)

        for w in (row, crow, self.status, self.ip, brow):
            box.append(w)
        self.win.set_child(box)
        self.win.present()

        self.refresh()
        if AUTO_REFRESH > 0:
            GLib.timeout_add_seconds(AUTO_REFRESH, self.auto_refresh)

    # ---------- helpers ----------
    def selected(self):
        i = self.dd.get_selected()
        return self.entries[i] if 0 <= i < len(self.entries) else None

    def set_busy(self, busy, text=None):
        self.busy = busy
        for w in (self.sw, self.dd, self.btn, self.del_btn):
            w.set_sensitive(not busy)
        if text:
            self.status.set_text(text)

    def auto_refresh(self):
        if not self.busy and not self.confirm_delete:
            self.refresh()
        return True

    def reset_delete(self):
        self.confirm_delete = False
        self.del_btn.set_label("Delete")
        return False

    # ---------- user actions ----------
    def on_toggle(self, sw, state):
        if self.busy:
            return True
        e = self.selected()
        if state and not e:
            return True
        if state:
            self.connect_entry(e)
        else:
            self.run_job(lambda: ssh("/system script run vpn-off"), "Turning VPN off...")
        return True

    def on_select(self, dd, _pspec):
        # VPN on: switch to the selected server right away (import it first if it is new).
        # VPN off: only select it; it connects when you turn the switch on.
        self.reset_delete()
        if self.busy or self.active == "off":
            return
        e = self.selected()
        if e and e["profile"] != self.active:
            self.connect_entry(e)

    def connect_entry(self, e):
        def job():
            prof = e["profile"]
            if prof is None:                      # new server from the folder: import it
                ok, msg = run_add(e["conf"], e["code"])
                if not ok:
                    return "error", f"⚠️ Import failed: {msg}"
                prof = "proton-" + e["code"]
            ssh(f':global vpnProfile "{prof}"; /system script run vpn-switch')
            return None, None
        self.run_job(job, f"Connecting to {e['label']}...")

    def on_delete(self, _btn):
        e = self.selected()
        if not e or self.busy:
            return
        if e["profile"] and e["profile"] == self.active:
            self.status.set_text("⚠️ This is the active server. Switch to another one or turn the VPN off, then delete it.")
            return
        if not self.confirm_delete:               # first click: ask for confirmation
            self.confirm_delete = True
            self.del_btn.set_label("Confirm")
            self.status.set_text(f"Click 'Confirm' to delete {e['label']}.")
            GLib.timeout_add_seconds(5, self.reset_delete)
            return
        self.reset_delete()

        def job():
            p = e["profile"]
            if p:
                ssh(f'/interface list member remove [find interface={p}]; '
                    f'/ip address remove [find interface={p}]; '
                    f'/interface wireguard peers remove [find interface={p}]; '
                    f'/interface wireguard remove [find name={p}]')
            if e["conf"]:
                os.makedirs(REMOVED_DIR, exist_ok=True)
                shutil.move(e["conf"], os.path.join(REMOVED_DIR, os.path.basename(e["conf"])))
            return "info", f"🗑 {e['label']} deleted. Remember to revoke it in your Proton account too."
        self.run_job(job, f"Deleting {e['label']}...")

    def run_job(self, job, msg):
        self.set_busy(True, msg)
        def work():
            kind, text = job() or (None, None)
            self.pending = (kind, text)
            GLib.timeout_add(1500, self.refresh_now)
        self.pending = (None, None)
        threading.Thread(target=work, daemon=True).start()

    # ---------- reading the state ----------
    def refresh(self):
        if self.busy:
            return False
        self.set_busy(True, "Checking...")
        return self.refresh_now()

    def refresh_now(self):
        threading.Thread(target=self.do_refresh, daemon=True).start()
        return False

    def do_refresh(self):
        code, out = ssh(STATUS_CMD)
        confs = scan_confs()
        try:
            with urllib.request.urlopen("https://ipinfo.io/json", timeout=6) as r:
                d = json.load(r)
            ipinfo = f"Public IP: {d.get('ip')} · {d.get('country')}"
        except Exception:
            ipinfo = "Public IP: could not be read"
        GLib.idle_add(self.apply, code, out, confs, ipinfo)

    def build_entries(self, profiles, keys, confs):
        entries, used = [], set()
        for p in profiles:
            c = confs.get(keys.get(p, ""))
            if c:
                used.add(keys[p])
            code = c["code"] if c else p.removeprefix("proton-")
            entries.append({"label": label_for_code(code), "profile": p,
                            "conf": c["path"] if c else None, "code": code})
        for k, c in confs.items():                  # .conf files in the folder that are not on the MikroTik
            if k not in used:
                entries.append({"label": label_for_code(c["code"]) + " · new", "profile": None,
                                "conf": c["path"], "code": c["code"]})
        entries.sort(key=lambda e: e["label"])
        return entries

    def apply(self, code, out, confs, ipinfo):
        lines = [l.strip() for l in out.splitlines()]
        profiles = [l[2:] for l in lines if l.startswith("P:")]
        keys = dict(l[2:].split(" ", 1) for l in lines if l.startswith("K:") and " " in l)
        active = next((l[2:] for l in lines if l.startswith("A:")), None)
        rule = next((l[2:] for l in lines if l.startswith("R:")), None)   # "true" = rule disabled
        ok = code == 0 and active is not None

        self.sw.handler_block(self.sw_handler)
        self.dd.handler_block(self.dd_handler)
        if ok:
            prev = self.selected()
            entries = self.build_entries(profiles, keys, confs)
            labels = [e["label"] for e in entries]
            if labels != [e["label"] for e in self.entries]:
                self.model.splice(0, self.model.get_n_items(), labels)
            self.entries = entries

            rule_on = rule != "true"
            on = active != "off" and rule_on
            self.active = active if on else "off"
            sel = next((i for i, e in enumerate(entries) if e["profile"] == active), None) if active != "off" else None
            if sel is None and prev:                # keep the previous selection
                sel = next((i for i, e in enumerate(entries) if e["conf"] == prev["conf"] and e["code"] == prev["code"]), None)
            if sel is None and not (0 <= self.dd.get_selected() < len(entries)):
                sel = 0 if entries else None       # previous selection was deleted: take the first
            if sel is not None:
                self.dd.set_selected(sel)
            self.sw.set_active(on)
            self.sw.set_state(on)

            label = next((e["label"] for e in entries if e["profile"] == active), active)
            if on:
                text = f"🟢 VPN on · {label}"
            elif active == "off" and rule == "false":
                text = "⚠️ Kill switch active without a profile: the LAN has no internet. Turn the VPN on."
            elif active != "off":
                text = f"⚠️ {label} is up, but the VPN rule is disabled: traffic leaves without the VPN."
            else:
                text = "🔴 VPN off"
            kind, msg = getattr(self, "pending", (None, None))
            if msg:
                text = msg + "\n" + text
            self.pending = (None, None)
            set_dock_icon(on)
        else:
            self.sw.set_active(self.sw.get_state())
            text = "⚠️ Cannot reach the MikroTik (SSH key?)"
        self.dd.handler_unblock(self.dd_handler)
        self.sw.handler_unblock(self.sw_handler)

        self.set_busy(False, text)
        self.sw.set_sensitive(ok and len(self.entries) > 0)
        self.dd.set_sensitive(ok and len(self.entries) > 0)
        self.ip.set_text(ipinfo)
        return False


if __name__ == "__main__":
    App().run(None)
