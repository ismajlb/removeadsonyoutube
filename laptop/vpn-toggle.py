#!/usr/bin/env python3
# VPN Toggle for MikroTik (Proton)
#  - ON/OFF switch
#  - server list: profiles on the MikroTik + every WireGuard .conf in ~/Documents/mikrotik
#    Selecting a server only selects it; nothing changes on the router.
#  - Connect: connects to the selected server (a new one is imported first)
#  - Delete: removes the selected server from the MikroTik and moves its .conf to
#    ~/Documents/mikrotik/removed (not possible for the connected server)
#  - Home tunnel: a separate switch for the Back To Home WireGuard connection on this
#    laptop (NetworkManager). Only needed away from home; it is never switched on or off
#    automatically.
#  - VPN devices: every tunnel the router has (MikroTik -> Proton, and each Back To Home
#    user such as the phone or this laptop), with the time of its last handshake.
import gi, os, re, shutil, subprocess, threading, time, json, socket, urllib.request
# GTK 4's GPU renderer loads the graphics drivers (about 60 MB more RAM); this small window does not need it
os.environ.setdefault("GSK_RENDERER", "cairo")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gdk, GLib

# Light glass look. Design only: every widget, text and action is the same as before.
# Colours are set explicitly, so the window stays readable with a dark system theme too.
GLASS_CSS = """
window.glass { background-image: linear-gradient(135deg, #cfe3f7 0%, #e7dcf7 55%, #d6f1e6 100%); color: #1c2433; }
window.glass label { color: #1c2433; }
window.glass label.dim-label { color: #4a5568; opacity: 1; }
window.glass image, window.glass arrow { color: #4a5568; }
window.glass label.title-3 { font-weight: 600; }
window.glass .glass-card { background-color: rgba(255,255,255,0.55); border: 1px solid rgba(255,255,255,0.95);
  border-radius: 14px; padding: 12px 14px; box-shadow: 0 6px 20px rgba(31,45,80,0.10); }
window.glass .glass-card.st-on { background-color: rgba(234,243,222,0.85); border-color: rgba(59,109,17,0.30); }
window.glass .glass-card.st-on label { color: #27500A; }
window.glass .glass-card.st-off { background-color: rgba(252,235,235,0.85); border-color: rgba(163,45,45,0.28); }
window.glass .glass-card.st-off label { color: #791F1F; }
window.glass .glass-card.st-warn { background-color: rgba(250,238,218,0.90); border-color: rgba(133,79,11,0.30); }
window.glass .glass-card.st-warn label { color: #633806; }
window.glass .glass-card.st-home { background-color: rgba(225,245,238,0.85); border-color: rgba(15,110,86,0.32); }
window.glass .glass-card.st-home label { color: #085041; }
window.glass button { background-image: none; background-color: rgba(255,255,255,0.70); border: 1px solid rgba(255,255,255,0.95);
  border-radius: 10px; box-shadow: 0 2px 6px rgba(31,45,80,0.08); min-height: 30px; }
window.glass button:hover { background-color: rgba(255,255,255,0.92); }
window.glass button:disabled { background-color: rgba(255,255,255,0.40); box-shadow: none; }
window.glass button:disabled label { color: rgba(28,36,51,0.45); }
window.glass button.suggested-action { background-color: rgba(29,158,117,0.90); border-color: rgba(15,110,86,0.45); }
window.glass button.suggested-action:hover { background-color: rgba(15,110,86,0.95); }
window.glass button.suggested-action label { color: #ffffff; }
window.glass button.suggested-action:disabled { background-color: rgba(29,158,117,0.35); }
window.glass button.suggested-action:disabled label { color: rgba(255,255,255,0.85); }
window.glass button.destructive-action { background-color: rgba(226,75,74,0.90); border-color: rgba(163,45,45,0.45); }
window.glass button.destructive-action label { color: #ffffff; }
window.glass stackswitcher { background-color: rgba(255,255,255,0.35); border-radius: 12px; padding: 3px; }
window.glass stackswitcher button { background-color: transparent; border-color: transparent; box-shadow: none; padding: 2px 12px; }
window.glass stackswitcher button label { color: #4a5568; }
window.glass stackswitcher button:checked { background-color: rgba(255,255,255,0.85); box-shadow: 0 2px 6px rgba(31,45,80,0.10); }
window.glass stackswitcher button:checked label { color: #1c2433; font-weight: 600; }
window.glass switch { background-image: none; background-color: rgba(28,36,51,0.20); border: none; }
window.glass switch:checked { background-color: #1D9E75; }
window.glass switch slider { background-image: none; background-color: #ffffff; border: none; box-shadow: 0 1px 3px rgba(0,0,0,0.25); }
window.glass popover > contents { background-color: rgba(255,255,255,0.98); border-radius: 12px; }
window.glass popover row:selected { background-color: rgba(29,158,117,0.15); }
"""


def load_css():
    prov = Gtk.CssProvider()
    if hasattr(prov, "load_from_string"):       # GTK 4.12 and newer
        prov.load_from_string(GLASS_CSS)
    else:
        prov.load_from_data(GLASS_CSS, -1)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def glass_card(*widgets, spacing=8):
    """A light glass card holding the given widgets (look only)."""
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    b.add_css_class("glass-card")
    for w in widgets:
        b.append(w)
    return b


def set_card_state(card, state):
    """Colour a card by state: on / off / warn / home, or None for plain glass."""
    for c in ("st-on", "st-off", "st-warn", "st-home"):
        card.remove_css_class(c)
    if state:
        card.add_css_class("st-" + state)

ROUTER = os.environ.get("VPN_ROUTER", "admin@192.168.88.1")
SSH_BASE = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5"]
# One shared SSH connection (ControlMaster), opened once and kept for 10 minutes.
# add-vpn-profile.sh uses the same socket when the app has it open.
MUX = ["-o", "ControlPath=" + os.path.expanduser("~/.ssh/cm-vpntoggle-%C")]
CONF_DIR = os.path.expanduser("~/Documents/mikrotik")
REMOVED_DIR = os.path.join(CONF_DIR, "removed")
ADD_SCRIPT = os.path.expanduser("~/.local/bin/add-vpn-profile.sh")
DESKTOP = os.path.expanduser("~/.local/share/applications/vpn-toggle.desktop")
ICON_ON = os.path.expanduser("~/.local/share/icons/vpn-on.svg")
ICON_OFF = os.path.expanduser("~/.local/share/icons/vpn-off.svg")
ICON_HOME = os.path.expanduser("~/.local/share/icons/vpn-home.svg")
STATE_FILE = os.path.expanduser("~/.cache/vpn-toggle/state")   # read by the tray helper (vpn-tray.py)
TRAY = os.path.expanduser("~/.local/bin/vpn-tray.py")
AUTO_REFRESH = 15   # seconds; 0 = manual refresh only
IP_MAX_AGE = 60     # seconds; the public IP is re-read after every action, otherwise at most this often
HANDSHAKE_WAIT = 8  # seconds to wait for the new tunnel after a switch
HOME_TUNNEL = os.environ.get("VPN_HOME_TUNNEL", "bth-home")   # NetworkManager connection (Back To Home)
ACTIVE_WINDOW = 180 # seconds; a tunnel with a handshake newer than this counts as connected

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

# Every WireGuard peer on the router: interface | comment | last handshake (no keys are read).
# on-error: a peer that never connected has no handshake, and one odd peer cannot break the list.
DEVICES_CMD = (
    ':foreach p in=[/interface wireguard peers find] do={:local h ""; '
    ':do {:set h [/interface wireguard peers get $p last-handshake]} on-error={}; '
    ':do {:put ("D:" . [/interface wireguard peers get $p interface] . "|" . '
    '[/interface wireguard peers get $p comment] . "|" . $h)} on-error={}}'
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


def set_dock_icon(state):
    # The live indicator is the tray (vpn-tray.py), which updates instantly. We only write the
    # state here; rewriting the .desktop Icon= was unreliable because GNOME caches the dock icon.
    state = state if state in ("on", "home", "off") else "off"
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w") as f:
            f.write(state)
        os.replace(tmp, STATE_FILE)
    except OSError:
        pass


def ensure_tray():
    # Start the tray helper if it is not already running (autostart also starts it at login).
    try:
        if subprocess.run(["pgrep", "-f", "vpn-tray.py"], capture_output=True).returncode == 0:
            return
        subprocess.Popen(["python3", TRAY], start_new_session=True)
    except OSError:
        pass


_mux_lock = threading.Lock()
_mux_ok = True      # set to False if the router refuses the shared connection
QUIET = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ensure_master():
    """Start the shared SSH connection if it is not running."""
    with _mux_lock:
        try:
            if subprocess.run(SSH_BASE + MUX + ["-O", "check", ROUTER], timeout=5, **QUIET).returncode == 0:
                return
            # -N -f: log in, then keep the connection in the background.
            # All its output goes to /dev/null, so no later call waits on its pipes.
            subprocess.run(SSH_BASE + MUX + ["-o", "ControlMaster=yes", "-o", "ControlPersist=600",
                                             "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
                                             "-N", "-f", ROUTER], timeout=15, **QUIET)
        except Exception:
            pass


def _run(opts, cmd):
    r = subprocess.run(SSH_BASE + opts + [ROUTER, cmd], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=25)
    return r.returncode, r.stdout.strip()


def router_reachable(timeout=2):
    """A quick TCP probe to the router's SSH port. When away with no tunnel, this fails in <=2s,
    so a refresh does not wait on several SSH connect timeouts (which stack to tens of seconds)."""
    host = ROUTER.split("@")[-1].split(":")[0]
    try:
        socket.create_connection((host, 22), timeout=timeout).close()
        return True
    except OSError:
        return False


def ssh(cmd):
    global _mux_ok
    try:
        if _mux_ok:
            ensure_master()
            # ControlMaster=no: use the shared connection if it is there, otherwise connect directly
            code, out = _run(MUX + ["-o", "ControlMaster=no"], cmd)
            if code != 255:
                return code, out
        code, out = _run(["-o", "ControlPath=none"], cmd)    # plain SSH
        if code == 0 and _mux_ok:
            _mux_ok = False             # plain works but the shared one did not: plain SSH from now on
            subprocess.run(SSH_BASE + MUX + ["-O", "exit", ROUTER], timeout=5, **QUIET)
        return code, out
    except Exception as e:
        return 1, str(e)


def fetch_ip():
    try:
        with urllib.request.urlopen("https://ipinfo.io/json", timeout=6) as r:
            d = json.load(r)
        return f"Public IP: {d.get('ip')} · {d.get('country')}"
    except Exception:
        return "Public IP: could not be read"


def handshake_age(text):
    """RouterOS last-handshake ('00:00:04', '4s', '1m3s') -> seconds; None if there was none."""
    text = text.strip()
    m = re.fullmatch(r"(?:(\d+)d)?\s*(\d+):(\d+):(\d+)", text)
    if m:
        d, h, mi, se = (int(x or 0) for x in m.groups())
        return ((d * 24 + h) * 60 + mi) * 60 + se
    parts = re.findall(r"(\d+)([wdhms])", text)
    if not parts:
        return None
    mult = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
    return sum(int(n) * mult[u] for n, u in parts)


def wait_handshake(prof, on_tick=None):
    """Poll the router until the new tunnel has a fresh handshake (or HANDSHAKE_WAIT runs out)."""
    end = time.monotonic() + HANDSHAKE_WAIT
    while time.monotonic() < end:
        code, out = ssh(f':put [/interface wireguard peers get [find interface={prof}] last-handshake]')
        age = handshake_age(out) if code == 0 else None
        if age is not None and age <= 15:
            return True
        if on_tick:
            on_tick()
        time.sleep(0.5)
    return False


def home_tunnel_state():
    """'up', 'down', or None if the NetworkManager connection does not exist."""
    try:
        r = subprocess.run(["nmcli", "-t", "-f", "NAME,ACTIVE", "connection", "show"],
                           capture_output=True, text=True, timeout=5)
    except Exception:
        return None
    for line in r.stdout.splitlines():
        name, _, active = line.rpartition(":")
        if name.replace("\\:", ":") == HOME_TUNNEL:
            return "up" if active == "yes" else "down"
    return None


def set_home_tunnel(up):
    try:
        r = subprocess.run(["nmcli", "connection", "up" if up else "down", HOME_TUNNEL],
                           capture_output=True, text=True, timeout=40)
        lines = [l for l in (r.stderr or r.stdout).splitlines() if l.strip()]
        return r.returncode == 0, (lines[-1] if lines else "")
    except Exception as e:
        return False, str(e)


def drop_shared_ssh():
    """The path to the router changed: close the shared SSH connection so the next call starts fresh."""
    try:
        subprocess.run(SSH_BASE + MUX + ["-O", "exit", ROUTER], timeout=5, **QUIET)
    except Exception:
        pass


def human_age(sec):
    if sec is None:
        return "never connected"
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if sec >= n:
            return f"{sec // n}{unit} ago"
    return f"{sec}s ago"


def device_lines(out, active_profile, label):
    """DEVICES_CMD output -> display lines: the MikroTik's Proton tunnel first, then each Back To Home user."""
    proton, users, seen = None, [], False
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("D:"):
            continue
        seen = True
        iface, _, rest = line[2:].partition("|")
        comment, _, hs = rest.partition("|")
        age = handshake_age(hs) if hs.strip() else None
        on = age is not None and age <= ACTIVE_WINDOW
        dot = "🟢" if on else "⚪"
        when = human_age(age) if on or age is None else "last seen " + human_age(age)
        if iface.startswith("proton-"):
            if iface == active_profile:
                proton = f"{dot} MikroTik → Proton · {label} · {when}"
        elif iface == "back-to-home-vpn":
            user = comment.removeprefix("back-to-home-vpn").strip()
            if user:                                # peers without a user name are RouterOS's own
                users.append((user, f"{dot} {user} → home · {when}"))
    if not seen:
        return ["Could not read the device list from the MikroTik."]
    lines = [proton or "⚪ MikroTik → Proton · off"]
    lines += [t for _, t in sorted(users)]
    return lines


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
        self.ip_time = -IP_MAX_AGE  # when the public IP was last read (time.monotonic)
        self.home_busy = False
        self.home_msg = None

    def do_activate(self):
        ensure_tray()
        if self.win:            # single instance
            self.win.present()
            return

        load_css()
        self.win = Gtk.ApplicationWindow(application=self, title="VPN Toggle")
        self.win.add_css_class("glass")
        self.win.set_default_size(400, 300)
        self.win.set_resizable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                      margin_top=24, margin_bottom=24, margin_start=24, margin_end=24)

        # Home tunnel (Back To Home): independent of the Proton part below
        hrow = Gtk.Box(spacing=12)
        htitle = Gtk.Label(label="Home tunnel", xalign=0, hexpand=True)
        htitle.add_css_class("title-3")
        self.hsw = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.hsw_handler = self.hsw.connect("state-set", self.on_home_toggle)
        hrow.append(htitle)
        hrow.append(self.hsw)
        self.hstatus = Gtk.Label(label="Checking...", xalign=0, wrap=True)
        self.hstatus.add_css_class("dim-label")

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
        self.conn_btn = Gtk.Button(label="Connect")
        self.conn_btn.add_css_class("suggested-action")
        self.conn_btn.connect("clicked", self.on_connect)
        self.del_btn = Gtk.Button(label="Delete")
        self.del_btn.connect("clicked", self.on_delete)
        self.btn = Gtk.Button(label="Refresh")
        self.btn.connect("clicked", lambda *_: self.refresh(force_ip=True))
        for b in (self.conn_btn, self.del_btn, self.btn):
            brow.append(b)

        self.devices = Gtk.Label(label="", xalign=0, wrap=True, vexpand=True, valign=Gtk.Align.START)
        self.dbtn = Gtk.Button(label="Refresh", halign=Gtk.Align.END)
        self.dbtn.connect("clicked", lambda *_: self.refresh(force_ip=True))

        # One tab per job: Proton on the router, the laptop's home tunnel, the list of VPN devices
        def page(*widgets):
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            for w in widgets:
                b.append(w)
            return b
        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.status_card = glass_card(self.status, self.ip, spacing=4)
        self.home_card = glass_card(hrow, self.hstatus)
        stack.add_titled(page(self.status_card, glass_card(row, crow), brow), "proton", "Proton VPN")
        stack.add_titled(page(self.home_card), "home", "Home tunnel")
        stack.add_titled(page(glass_card(self.devices), self.dbtn), "devices", "Devices")
        box.append(Gtk.StackSwitcher(stack=stack, halign=Gtk.Align.CENTER))
        box.append(stack)
        self.win.set_child(box)
        self.win.present()

        self.refresh(force_ip=True)
        if AUTO_REFRESH > 0:
            GLib.timeout_add_seconds(AUTO_REFRESH, self.auto_refresh)

    # ---------- helpers ----------
    def selected(self):
        i = self.dd.get_selected()
        return self.entries[i] if 0 <= i < len(self.entries) else None

    def set_busy(self, busy, text=None):
        self.busy = busy
        for w in (self.sw, self.dd, self.btn, self.del_btn, self.conn_btn, self.dbtn):
            w.set_sensitive(not busy)
        if text:
            self.status.set_text(text)
        if not busy:
            self.update_buttons()

    def update_buttons(self):
        """Connect and Delete follow the selected server."""
        e = self.selected()
        connected = bool(e and e["profile"] and e["profile"] == self.active)
        self.conn_btn.set_label("Connected" if connected else "Connect")
        self.conn_btn.set_sensitive(bool(e) and not connected and not self.busy)
        self.del_btn.set_sensitive(bool(e) and not connected and not self.busy)

    def auto_refresh(self):
        if not self.busy and not self.confirm_delete:
            self.refresh()
        return True

    def reset_delete(self):
        if self.confirm_delete:                   # cancelled: put the normal status back
            self.status.set_text(getattr(self, "last_status", ""))
        self.confirm_delete = False
        self.del_btn.set_label("Delete")
        self.del_btn.remove_css_class("destructive-action")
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
        self.sw.handler_block(self.sw_handler)
        self.sw.set_active(state)   # show the new position right away; the router confirms it after
        self.sw.handler_unblock(self.sw_handler)
        return True

    def on_home_toggle(self, sw, state):
        if self.home_busy:
            return True
        self.home_busy = True
        self.hsw.set_sensitive(False)
        self.hstatus.set_text("Connecting to home..." if state else "Disconnecting from home...")
        def work():
            ok, msg = set_home_tunnel(state)
            drop_shared_ssh()
            GLib.idle_add(self.home_done, ok, msg)
        threading.Thread(target=work, daemon=True).start()
        return True                 # the switch moves when NetworkManager confirms

    def home_done(self, ok, msg):
        self.home_busy = False
        if not ok:
            self.home_msg = f"⚠️ {msg or 'Could not change the home tunnel.'}"
        self.apply_home(home_tunnel_state())
        self.refresh(force_ip=True)               # the router may be reachable now (or not anymore)
        return False

    def apply_home(self, st):
        on = st == "up"
        self.hsw.handler_block(self.hsw_handler)
        self.hsw.set_active(on)
        self.hsw.set_state(on)
        self.hsw.handler_unblock(self.hsw_handler)
        self.hsw.set_sensitive(st is not None and not self.home_busy)
        if st is None:
            text = f"Not set up: no NetworkManager connection named '{HOME_TUNNEL}'."
        elif on:
            text = "🏠 Connected to home through Back To Home."
        else:
            text = "Off. Only needed when you are away from home."
        if self.home_msg:
            text = self.home_msg + "\n" + text
            self.home_msg = None
        self.hstatus.set_text(text)
        set_card_state(self.home_card, "home" if on else None)

    def on_select(self, dd, _pspec):
        # Selecting only selects: use Connect (or the switch) to connect, Delete to delete.
        self.reset_delete()
        self.update_buttons()

    def on_connect(self, _btn):
        e = self.selected()
        if e and not self.busy:
            self.connect_entry(e)

    def connect_entry(self, e):
        def job():
            prof = e["profile"]
            if prof is None:                      # new server from the folder: import it
                ok, msg = run_add(e["conf"], e["code"])
                if not ok:
                    return "error", f"⚠️ Import failed: {msg}"
                prof = "proton-" + e["code"]
            code, _ = ssh(f':global vpnProfile "{prof}"; /system script run vpn-switch')
            if code != 0:
                return "error", f"⚠️ Could not switch to {e['label']}."
            dots = [0]
            def tick():
                dots[0] += 1
                GLib.idle_add(self.status.set_text, f"Connecting to {e['label']}, waiting for the tunnel" + "." * (dots[0] % 4))
            if not wait_handshake(prof, tick):
                return "error", f"⚠️ No handshake from {e['label']} yet: the server may be down or slow. Try another one."
            return None, None
        self.run_job(job, f"Connecting to {e['label']}...")

    def on_delete(self, _btn):
        e = self.selected()
        if not e or self.busy:
            return
        if e["profile"] and e["profile"] == self.active:
            self.status.set_text("⚠️ This is the connected server. Connect to another one or turn the VPN off, then delete it.")
            return
        if not self.confirm_delete:               # first click: ask for confirmation
            self.confirm_delete = True
            self.del_btn.set_label("Confirm")
            self.del_btn.add_css_class("destructive-action")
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
            GLib.idle_add(self.refresh_now, True)      # no fixed wait: refresh as soon as the job is done
        self.pending = (None, None)
        threading.Thread(target=work, daemon=True).start()

    # ---------- reading the state ----------
    def refresh(self, force_ip=False):
        if self.busy:
            return False
        self.set_busy(True, "Checking...")
        return self.refresh_now(force_ip)

    def refresh_now(self, force_ip=False):
        threading.Thread(target=self.do_refresh, args=(force_ip,), daemon=True).start()
        return False

    def do_refresh(self, force_ip):
        # The router and the public IP are read in parallel; the IP only when it can have changed.
        ip_box, t = {}, None
        if force_ip or time.monotonic() - self.ip_time > IP_MAX_AGE:
            t = threading.Thread(target=lambda: ip_box.update(v=fetch_ip()), daemon=True)
            t.start()
        if router_reachable():
            code, out = ssh(STATUS_CMD)
            devs = ssh(DEVICES_CMD)[1] if code == 0 else ""
        else:
            code, out, devs = 1, "", ""   # unreachable: skip SSH, report at once (no long timeouts)
        confs = scan_confs()
        if t:
            t.join(7)
        GLib.idle_add(self.apply, code, out, confs, ip_box.get("v"), home_tunnel_state(), devs)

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

    def apply(self, code, out, confs, ipinfo, home=None, devs=""):
        if not self.home_busy:
            self.apply_home(home)
        lines = [l.strip() for l in out.splitlines()]
        profiles = [l[2:] for l in lines if l.startswith("P:")]
        keys = dict(l[2:].split(" ", 1) for l in lines if l.startswith("K:") and " " in l)
        active = next((l[2:] for l in lines if l.startswith("A:")), None)
        rule = next((l[2:] for l in lines if l.startswith("R:")), None)   # "true" = rule disabled
        ok = code == 0 and active is not None
        on = False                      # Proton confirmed on (only set in the reachable branch)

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
            sel = None
            if prev:                                # keep what the user selected
                sel = next((i for i, e in enumerate(entries) if e["conf"] == prev["conf"] and e["code"] == prev["code"]), None)
            if sel is None and active != "off":     # first start, or it was deleted: the connected one
                sel = next((i for i, e in enumerate(entries) if e["profile"] == active), None)
            if sel is None and not (0 <= self.dd.get_selected() < len(entries)):
                sel = 0 if entries else None       # previous selection was deleted: take the first
            if sel is not None:
                self.dd.set_selected(sel)
            self.sw.set_active(on)
            self.sw.set_state(on)

            label = next((e["label"] for e in entries if e["profile"] == active), active)
            self.devices.set_text("\n".join(device_lines(devs, active if on else "off", label)))
            if on:
                text = f"🟢 VPN on · {label}"
            elif active == "off" and rule == "false":
                text = "⚠️ Kill switch active without a profile: the LAN has no internet. Turn the VPN on."
            elif active != "off":
                text = f"⚠️ {label} is up, but the VPN rule is disabled: traffic leaves without the VPN."
            else:
                text = "🔴 VPN off"
            self.last_status = text
            kind, msg = getattr(self, "pending", (None, None))
            if msg:
                text = msg + "\n" + text
            self.pending = (None, None)
        else:
            self.sw.set_active(self.sw.get_state())
            self.devices.set_text("Unknown: the MikroTik cannot be reached.")
            text = ("⚠️ Cannot reach the MikroTik. Away from home? Turn it on in the Home tunnel tab."
                    if home == "down" else "⚠️ Cannot reach the MikroTik (SSH key?)")
        self.dd.handler_unblock(self.dd_handler)
        self.sw.handler_unblock(self.sw_handler)

        # Dock icon: Home tunnel up -> house (your laptop reaches home but exits on the home IP, not Proton);
        # else green only when the router is reachable and Proton is on; otherwise red. Never a stale green:
        # when the router cannot be reached, "on" stays False, so the icon drops to red at once.
        if not self.home_busy:
            set_dock_icon("home" if home == "up" else ("on" if on else "off"))

        self.set_busy(False, text)
        set_card_state(self.status_card, "on" if on else ("off" if ok and text.endswith("🔴 VPN off") else "warn"))
        self.sw.set_sensitive(ok and len(self.entries) > 0)
        self.dd.set_sensitive(ok and len(self.entries) > 0)
        if not ok:
            self.conn_btn.set_sensitive(False)
            self.del_btn.set_sensitive(False)
        if ipinfo is not None:
            self.ip.set_text(ipinfo)
            self.ip_time = time.monotonic()
        return False


if __name__ == "__main__":
    App().run(None)
