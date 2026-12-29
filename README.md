# removeadsonyoutube: MikroTik + Proton VPN toggle

Route a whole home LAN through **Proton VPN (WireGuard)** on a **MikroTik** router, and control it from an Ubuntu desktop with a one-click switch.

> **Full guide with diagrams** (quick start, how it works, everyday use, troubleshooting): [`docs/GUIDE.md`](docs/GUIDE.md)

> **About the name:** YouTube shows no ads in Albania, so with an Albanian Proton server the whole LAN gets ad-free YouTube. That comes from the server's country, not from this project; the router adlist blocks regular ad domains but not YouTube's own ads.

## Features

**Router (RouterOS 7)**
- All LAN traffic goes through the tunnel via policy routing (`proton` routing table)
- **Kill switch**: if the tunnel is down, the LAN has no internet instead of leaking
- **No DNS leaks**: router DNS uses Proton's resolver (10.2.0.1), port 53 is forced to the router, DNS-over-TLS (853) is blocked
- Router-level **adblock** with RouterOS `adlist` (StevenBlack hosts)
- **One profile per server** (`proton-al-40`, `proton-de-253`, …) with `vpn-switch`, `vpn-on`, `vpn-off` scripts

**Desktop (Ubuntu, GTK 4)**
- **VPN Toggle** app with three tabs:
  - **Proton VPN**: ON/OFF switch, server list, **Connect** and **Delete** buttons, public IP, and a three-state dock icon (green = exiting through Proton, house = Back To Home up, red = off or router unreachable)
  - **Home tunnel**: a switch for this laptop's MikroTik **Back To Home** connection (`bth-home`), only needed away from home; never switched automatically
  - **Devices**: every VPN tunnel the router has (MikroTik → Proton, and each Back To Home device such as a phone or this laptop) with its last handshake
- Lists every profile on the router **and** every WireGuard `.conf` in `~/Documents/mikrotik`
- Selecting a server changes nothing; **Connect** connects to it (importing it first if it is new), **Delete** removes it (with confirmation; not the connected one)
- Fast: one shared SSH connection to the router (ControlMaster), shows "VPN on" as soon as the new tunnel has a handshake, and warns if a server does not answer
- Light: drawn without the GPU (GTK `cairo` renderer), about 80 MB RAM
- **Auto-import**: download a WireGuard config from Proton and it is moved out of `~/Downloads`, locked down (`chmod 600`) and added to the router automatically (systemd user path unit)

## Layout

```
mikrotik/
  mikrotik-base.rsc       routing, kill switch, DNS, adlist (fresh router)
  mikrotik-scripts.rsc    vpn-switch / vpn-on / vpn-off (also for updates)
laptop/
  install-laptop.sh       installs everything below for the current user
  vpn-toggle.py           the GTK 4 app
  add-vpn-profile.sh      adds one WireGuard .conf as a router profile
  vpn-import.sh           auto-import from ~/Downloads
  vpn-import.path/.service  systemd user units that trigger the import
  vpn-on.svg, vpn-off.svg dock icons
docs/
  GUIDE.md                the full guide
  img/fig1–5.svg          its diagrams
TESTING.md                what has been tested on real hardware
```

## Requirements

- MikroTik with RouterOS 7 and default config (LAN `192.168.88.0/24`, bridge `192.168.88.1`)
- Proton VPN plan with WireGuard router configs
- Ubuntu with GNOME (`python3-gi`, `gir1.2-gtk-4.0`), `ssh`, `notify-send`

## Install

1. **SSH key to the router** (the app uses key auth only):
   ```bash
   ssh-keygen -t ed25519
   scp ~/.ssh/id_ed25519.pub admin@192.168.88.1:
   ssh admin@192.168.88.1 "/user ssh-keys import public-key-file=id_ed25519.pub user=admin"
   ```
2. **Router base** (fresh device only; for an existing setup import only `mikrotik-scripts.rsc`):
   ```bash
   cd mikrotik
   scp mikrotik-base.rsc mikrotik-scripts.rsc admin@192.168.88.1:
   ssh admin@192.168.88.1 "/import file-name=mikrotik-base.rsc verbose=yes"
   ```
3. **Desktop**:
   ```bash
   cd laptop && bash install-laptop.sh
   ```
4. **Servers**: in your Proton account create a WireGuard config (platform *Router*) and download it. It is imported automatically. The profile name comes from the file name: `wg-AL-40.conf` → `proton-al-40`.

Different router address or user? `export VPN_ROUTER=user@ip` before running the scripts.

## Usage

- Open **VPN Toggle**, select a server, click **Connect** (or flip the switch).
- **Away from home:** open the **Home tunnel** tab and turn it on; the Proton VPN tab then reaches the router as usual. Turn it off again at home. Setting up Back To Home on the router, the phone and the laptop: [home-remote-access](https://github.com/ismajlb/home-remote-access).
- **Devices** tab: which tunnels are up right now (🟢 = handshake in the last 3 minutes). It is refreshed together with the other tabs, every 15 seconds and on **Refresh**.
- From a terminal:
  ```bash
  ssh admin@192.168.88.1 ':global vpnProfile "proton-al-40"; /system script run vpn-switch'
  ssh admin@192.168.88.1 '/system script run vpn-off'
  ```
- Import log: `~/Documents/mikrotik/import.log`

## Security notes

- WireGuard `.conf` files contain **private keys**. They are ignored by `.gitignore`; never commit, paste or share them. If one leaks, revoke it in your Proton account and download a new one.
- `/interface wireguard print terse` and `/export show-sensitive` print private keys. Use `print` without `terse` to inspect profiles.
- Proton gives every WireGuard client `10.2.0.2`, so only one profile is active at a time (the scripts enforce this).

## Status

Tested on a MikroTik cAP ax (RouterOS 7.19.4) and Ubuntu with GNOME. What has been tested on real hardware and what only in simulation: [`TESTING.md`](TESTING.md).

## License

MIT
