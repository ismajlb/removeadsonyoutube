# Proton VPN for the whole home network, on MikroTik

Every device behind a MikroTik router goes through Proton VPN: kill switch, no DNS leaks, network-wide adblock, and a one-click app on an Ubuntu desktop.

Tested on a MikroTik cAP ax with RouterOS 7.19.4 and Ubuntu (GNOME). What has been tested on real hardware is listed in [`TESTING.md`](../TESTING.md).

## Contents

1. [What this is](#1-what-this-is)
2. [Quick start](#2-quick-start)
3. [How it works](#3-how-it-works)
4. [Everyday use](#4-everyday-use)
5. [What the router configuration does](#5-what-the-router-configuration-does)
6. [Checking that it works](#6-checking-that-it-works)
7. [Troubleshooting](#7-troubleshooting)
8. [Security](#8-security)
9. [Reference: files, commands, glossary](#9-reference-files-commands-glossary)

---

## 1. What this is

> **In short:** the MikroTik does all the VPN work for every device on its network. The laptop only has a remote control: an app with a switch, a list of servers and Connect / Delete buttons.

Many ISP routers cannot run a VPN, and installing a VPN app on every phone, TV and laptop is tedious. Here a **MikroTik** sits behind the ISP router and creates its own network. Everything connected to it reaches the internet through an encrypted **WireGuard** tunnel to **Proton VPN**, in the country you choose.

![Figure 1: two networks; devices on the MikroTik network use the tunnel](img/fig1.svg)

*Figure 1. Two networks. The ISP network stays as it is; devices on the MikroTik network use the purple tunnel.*

### What you get

| Feature | What it means for you |
|---|---|
| **VPN for every device** | Phone, TV, laptop: nothing to install on them. Connect them to the MikroTik's Wi-Fi. |
| **Many servers** | One profile per Proton server. Only one is active at a time; switching takes a click. |
| **Kill switch** | If the tunnel drops, devices lose internet instead of silently using your real IP. |
| **No DNS leaks** | While the VPN is on, your ISP cannot see which websites you look up. |
| **Adblock** | About 86,000 ad and tracker domains are blocked on the router, with or without the VPN. |
| **Desktop app** | VPN Toggle on Ubuntu, in three tabs: **Proton VPN** (ON/OFF switch, server list, Connect and Delete, public IP, three-state dock icon), **Home tunnel** (reach home from elsewhere through MikroTik Back To Home) and **Devices** (which VPN tunnels are up). |
| **Auto-import** | Download a server config from Proton and it is added to the router by itself. |

> [!TIP]
> **About the project name:** YouTube shows no ads in Albania. With an Albanian Proton server, every device on the network gets YouTube without ads. That comes from the server's country, not from this project: the router's adblock stops ordinary ad domains, but not YouTube's own ads.

---

## 2. Quick start

> **In short:** five steps, about 15 minutes. Steps 1–4 are done once; step 5 is how you add every server from now on.

**You need**

- A **MikroTik** with RouterOS 7 and its default configuration, `ether1` plugged into the ISP router. Its network is `192.168.88.0/24` and its address `192.168.88.1`.
- An **Ubuntu** laptop (GNOME) connected to the MikroTik's network, with `git`.
- A **Proton VPN** plan that allows WireGuard configs for routers.

> [!NOTE]
> **Where to type what:** commands starting with `/` are RouterOS commands: run them on the router, or from the laptop as `ssh admin@192.168.88.1 "/ip dns print"`. Everything else goes in the laptop terminal.

### Step 1 — Get the files

```bash
git clone https://github.com/ismajlb/removeadsonyoutube.git ~/removeadsonyoutube
```

No git? On GitHub: **Code → Download ZIP**, and unpack it to `~/removeadsonyoutube`.

### Step 2 — Let the laptop log in to the router without a password

```bash
ls ~/.ssh/id_ed25519.pub || ssh-keygen -t ed25519
scp ~/.ssh/id_ed25519.pub admin@192.168.88.1:
ssh admin@192.168.88.1 "/user ssh-keys import public-key-file=id_ed25519.pub user=admin"
ssh -o BatchMode=yes admin@192.168.88.1 ":put ok"     # must print: ok
```

### Step 3 — Set up the router (once, on a router with the default config)

```bash
cd ~/removeadsonyoutube/mikrotik
scp mikrotik-base.rsc mikrotik-scripts.rsc admin@192.168.88.1:
ssh admin@192.168.88.1 "/import file-name=mikrotik-base.rsc verbose=yes"
```

Nothing changes yet: the VPN stays off until a server exists. [Chapter 5](#5-what-the-router-configuration-does) explains this file.

### Step 4 — Install the desktop part

```bash
cd ~/removeadsonyoutube/laptop && bash install-laptop.sh
```

It shows `1/6` to `6/6`. Then **Super** → **VPN Toggle** → **Add to Favorites**. GTK 4 missing? `sudo apt install python3-gi gir1.2-gtk-4.0`

### Step 5 — Add a server and connect

1. **account.protonvpn.com → Downloads → WireGuard configuration**: platform **Router**, pick a server, **Create**, download. It must be **WireGuard** (`.conf`), not OpenVPN.
2. A notification says e.g. *proton-de-253 added*. Open VPN Toggle, select the server and click **Connect**: after a few seconds it shows **🟢 VPN on**, and the IP shows the server's country.
3. **Check it:** on **dnsleaktest.com**, the extended test lists only servers in that country, none from your ISP (more in [chapter 6](#6-checking-that-it-works)).

---

## 3. How it works

> **In short:** the router sends the LAN's traffic into the tunnel by *source* address, blocks it if the tunnel is down, and answers all DNS questions itself through the tunnel. The laptop app just reads and changes that state over SSH.

### 3.1 The tunnel

**WireGuard** is a simple VPN over UDP. The router holds your **private key** (your identity at Proton) and the server's **public key**. Traffic sent into the profile's interface, e.g. `proton-de-253`, is encrypted and sent to the server. Your ISP sees only encrypted UDP packets. The two sides renew a **handshake** about every 2 minutes; if the last one is more than 3 minutes old, the tunnel is down.

Every Proton server gives the client the same address, `10.2.0.2`, and the same DNS, `10.2.0.1`. That is why **only one profile can be active at a time**: switching servers means disabling one profile and enabling another.

### 3.2 Which traffic goes into the tunnel

Normal routing chooses a path by **destination**. Here the choice is made by **source**: traffic *from* the LAN goes into the tunnel, while the router's own traffic (including the encrypted tunnel packets themselves) goes straight to the ISP. Two **routing rules** and a separate routing table called `proton` do this:

![Figure 2: the routing decision for every packet from the LAN](img/fig2.svg)

*Figure 2. The decision made for every packet from the LAN. The first matching rule wins.*

- **"Local LAN"** keeps local traffic (to the router itself and the ISP network) out of the tunnel. Without it you could lock yourself out of the router.
- **"VPN"** is the ON/OFF key. When it is on, LAN traffic may use **only** the `proton` table.
- The `proton` table has one route: everything → the active profile. Switching servers just changes that route.

### 3.3 The kill switch

The "VPN" rule uses `lookup-only-in-table`, not `lookup`. With plain `lookup`, a dead tunnel would make the router fall back to the normal table, and traffic would leave with your real IP without anyone noticing. With `lookup-only-in-table`, there is no fallback: the packet is refused (*Destination Host Unreachable*). No internet is better than an exposed IP.

> [!WARNING]
> **One consequence:** to turn the VPN off on purpose, the "VPN" rule must be disabled **before** the tunnel, or the kill switch cuts the network. The `vpn-off` script and the app always do it in that order.

### 3.4 DNS: no leaks

A **DNS leak** means the traffic is in the tunnel but the questions "where is youtube.com?" still go to the ISP, who then knows every site you visit. Here every DNS question goes to the MikroTik, and the MikroTik asks only Proton's DNS, through the tunnel:

![Figure 3: the path of a DNS question](img/fig3.svg)

*Figure 3. A DNS question. Blocked domains are answered with 0.0.0.0; everything else goes to Proton's DNS inside the tunnel.*

- The DNS servers the ISP hands out are ignored (`use-peer-dns=no`).
- Devices with a hard-coded DNS such as `8.8.8.8` are redirected to the MikroTik anyway.
- Encrypted DNS-over-TLS (Android "Private DNS", port 853) is blocked, so phones fall back to normal DNS.
- **Adblock** lives in the same place: the MikroTik checks a list of about 86,000 ad domains *before* asking upstream. That is why it works with the VPN off too.

### 3.5 The desktop app

![Figure 4: VPN Toggle and the router](img/fig4.svg)

*Figure 4. VPN Toggle. It never "remembers" the state: it always reads it from the router.*

- **Select, then act.** Selecting a server in the list changes nothing. **Connect** connects to the selected server, **Delete** deletes it. So you can delete server 2 while connected to server 1.
- **The router is the source of truth.** Every 15 seconds and after every action, the app reads the profiles, the active one and the "VPN" rule in one SSH call (and the device list in a second one). Changes made in the terminal or in WebFig show up too.
- **Fast.** One SSH connection is opened and reused for 10 minutes, so a refresh takes a fraction of a second. If the router refused that, the app would quietly use normal SSH.
- **Honest status.** After Connect it waits for the new tunnel's handshake before showing 🟢. No handshake within 8 seconds: it tells you the server may be down.
- **The dock icon has three states**, so it never shows a stale "on" when you are away:
  - 🟢 **green** — the router is reachable and Proton is on, so traffic exits through Proton (you are on the MikroTik network at home).
  - 🏠 **house** — the Home tunnel is on: your laptop reaches home from elsewhere. It stays house even if Proton is on at the router, because Back To Home traffic exits on the home IP, not through Proton.
  - 🔴 **red** — neither: the VPN is off, or the router cannot be reached (away from home with the Home tunnel off). When a status read fails, the icon drops to red at once rather than holding the last green.
- **Light.** The window is drawn without the GPU (GTK's `cairo` renderer), which saves about 40% of RAM (about 80 MB instead of 137 MB). Start it with `GSK_RENDERER=gl` to use the GPU anyway.
- **Warnings for odd states,** e.g. the kill switch on with no profile active (the LAN has no internet). Turning the switch on fixes them.
- **Names from your files.** Profiles are matched to the `.conf` files by the server's public key, so `proton-de-253` shows as **Germany #253**.

The window has three tabs. Everything above is the **Proton VPN** tab; the other two:

- **Home tunnel.** A switch for the laptop's own WireGuard connection to the router through MikroTik **Back To Home** (a NetworkManager connection named `bth-home`). It is only needed away from home, and only you switch it: the app never turns it on or off by itself. When the router cannot be reached and the tunnel is off, the Proton VPN tab says so. Setting it up: [home-remote-access](https://github.com/ismajlb/home-remote-access).
- **Devices.** Every VPN tunnel the router has: the MikroTik's own tunnel to Proton, and each Back To Home device (phone, laptop, …) by its user name. 🟢 means a handshake in the last 3 minutes, ⚪ shows when it was last connected. Only names and handshake times are read, never keys.
- **One refresh for all tabs.** Every 15 seconds and on **Refresh**, the app reads the Proton state and the device list (two commands over the shared SSH connection) and the state of `bth-home` (`nmcli`, on the laptop).

### 3.6 Auto-import

![Figure 5: what happens after you download a server config](img/fig5.svg)

*Figure 5. What happens after you download a server config. You only do step 1, then select the server and click Connect.*

---

## 4. Everyday use

> **In short:** everything is in VPN Toggle. The terminal commands are there for when the laptop is not at hand.

| I want to… | In VPN Toggle | From a terminal |
|---|---|---|
| **Turn the VPN on/off** | The switch (on = the selected server) | `ssh admin@192.168.88.1 "/system script run vpn-on"` (or `vpn-off`) |
| **Use another server** | Select it, click **Connect**. With the VPN on, it switches in 3–5 s; the kill switch protects traffic meanwhile. | `ssh admin@192.168.88.1 ':global vpnProfile "proton-de-253"; /system script run vpn-switch'` |
| **Add a server** | Download its config from Proton; it appears in the list by itself. | See [Adding a server by hand](#adding-a-server-by-hand). |
| **Remove a server** | Select it, click **Delete**, then **Confirm** within 5 s. Not possible for the connected server (the button is greyed out). | See [Removing a server by hand](#removing-a-server-by-hand). |
| **See what is going on** | The status line, the public IP, the dock icon (green / house / red) | `/interface wireguard print` (active profile has `R`), `/log print where message~"VPN"` |
| **Reach home when away** | **Home tunnel** tab → switch on; off again when you are back | `nmcli connection up bth-home` (`down` to stop) |
| **See which VPN devices are connected** | **Devices** tab | `/interface wireguard peers print detail proplist=name,interface,comment,last-handshake` |

The **Connect** button shows **Connected** when the selected server is the one in use.

### A server is slow or does not answer

Select another server and click **Connect**. If the app says *No handshake from … yet*, that server is down or overloaded. Proton sometimes gives one physical server several numbers; if a newly downloaded config is the same server as one you already have, the import says so and adds nothing.

Open pages may keep using the old server for a while. To move all connections at once: `/ip firewall connection remove [find]` on the router (SSH may drop for a moment).

### What the list shows

| Entry | Meaning |
|---|---|
| **Germany #253** | A profile on the router, named from its file `wg-DE-253.conf`. |
| **Germany #253 · new** | A config in `~/Documents/mikrotik` that is not on the router yet. **Connect** imports it and connects. |
| **Germany (DE)** | A profile on the router without a matching file (e.g. added by hand under the name `proton-de`). |

### What happens to the files

| You download… | Auto-import… |
|---|---|
| a new server, e.g. `wg-DE-253.conf` or `Proton_VPN_Wireguard_City-DE-253.conf` | saves it as `~/Documents/mikrotik/wg-DE-253.conf` and adds `proton-de-253`. |
| the same file twice (`wg-DE-253 (1).conf`) | keeps one copy and deletes the other. |
| a server you already have under another number | adds nothing; keeps the file so the app can name the existing profile. |
| a config that cannot work (wrong address or DNS, or the name is taken by another server) | moves it to `~/Documents/mikrotik/rejected/` and tells you why. |
| an OpenVPN file, or any other file | leaves it alone. |

Deleted servers go to `~/Documents/mikrotik/removed/`. After deleting, also delete (revoke) the config in your Proton account, so its key stops working.

### Adding a server by hand

```bash
mv ~/Downloads/wg-DE-253.conf ~/Documents/mikrotik/ && chmod 600 ~/Documents/mikrotik/wg-DE-253.conf
~/.local/bin/add-vpn-profile.sh ~/Documents/mikrotik/wg-DE-253.conf de-253
```

The last word becomes the profile name (`proton-de-253`): 2–15 lowercase letters, digits or `-`.

### Removing a server by hand

```
/interface list member remove [find interface=proton-de-253]
/ip address remove [find interface=proton-de-253]
/interface wireguard peers remove [find interface=proton-de-253]
/interface wireguard remove [find name=proton-de-253]
```

Connect to another server (or turn the VPN off) first.

### The two normal states

| On the router | VPN ON (Germany #253) | VPN OFF |
|---|---|---|
| Profiles `proton-*` | `proton-de-253` running, the rest disabled | all disabled |
| Rule "VPN" | enabled | disabled |
| DNS servers | `10.2.0.1` (Proton) | `1.1.1.1, 8.8.8.8` |
| Public IP | Proton's, in Germany | your ISP's |
| Adblock | active | active |

> [!WARNING]
> **The one bad state:** rule "VPN" enabled but no profile running. Devices have no internet while the router itself seems fine. VPN Toggle warns about it; turning the switch on (or `vpn-on` / `vpn-off`) fixes it.

---

## 5. What the router configuration does

> **In short:** `mikrotik-base.rsc` adds two routing rules, makes DNS leak-proof, turns on adblock and installs three scripts. Each profile added later is four objects.

This chapter explains the file you imported in step 3, so you can check or adapt it. It assumes the RouterOS default configuration: `bridge` with `192.168.88.1/24`, a DHCP server, a DHCP client on `ether1`, the `LAN`/`WAN` interface lists and the default firewall.

### Routing and kill switch

```
/routing table add name=proton fib
/routing rule add dst-address=192.168.0.0/16 action=lookup-only-in-table table=main comment="Local LAN"
/routing rule add src-address=192.168.88.0/24 action=lookup-only-in-table table=proton comment="VPN" disabled=yes
```

"Local LAN" must come first ([section 3.2](#32-which-traffic-goes-into-the-tunnel)). "VPN" starts **disabled**: with no server yet, enabling it would cut the network. The route in the `proton` table is created later by `vpn-switch`.

### DNS without leaks

```
/ip dhcp-client set [find interface=ether1] use-peer-dns=no
/ip dns set servers=1.1.1.1,8.8.8.8 allow-remote-requests=yes cache-size=16384KiB
/ip dhcp-server network set [find address="192.168.88.0/24"] dns-server=192.168.88.1
/ip firewall nat add chain=dstnat in-interface=bridge protocol=udp dst-port=53 action=redirect to-ports=53 comment="Force DNS udp"
/ip firewall nat add chain=dstnat in-interface=bridge protocol=tcp dst-port=53 action=redirect to-ports=53 comment="Force DNS tcp"
/ip firewall filter add chain=forward in-interface=bridge protocol=tcp dst-port=853 action=reject comment="Block DoT"
```

The router becomes the DNS server for the LAN and ignores the ISP's DNS. `1.1.1.1, 8.8.8.8` are used only while the VPN is off; `vpn-switch` replaces them with `10.2.0.1`. The DNS service is not reachable from outside: the default firewall drops everything to the router that does not come from the LAN.

### Adblock

```
/ip dns adlist add url=https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts ssl-verify=no
```

The list is kept in the DNS cache, which is why the cache is raised to 16 MiB. With the default 2 MiB, loading stops with *max cache size reached*. RouterOS refreshes the list by itself.

### The three scripts

| Script | What it does |
|---|---|
| `vpn-switch` | Turns on the profile named in `$vpnProfile` and turns the others off, points the `proton` route at it, sets DNS to `10.2.0.1` and enables the "VPN" rule. The rule stays on during the switch, so nothing leaks in between. |
| `vpn-on` | Turns on the last used profile. After a reboot it takes the one that is still enabled, or else the first one. |
| `vpn-off` | Disables the "VPN" rule first, then restores the public DNS and turns all profiles off. |

Each writes `VPN ON: proton-de-253` or `VPN OFF` to the log when it succeeds.

### One profile = four objects

`add-vpn-profile.sh` reads the private key, the server's public key and the endpoint from the `.conf` and creates:

```
/interface wireguard add name=proton-de-253 mtu=1420 private-key="..." disabled=yes
/interface wireguard peers add interface=proton-de-253 public-key="..." endpoint-address=... endpoint-port=51820 \
    allowed-address=0.0.0.0/0 persistent-keepalive=25s
/ip address add address=10.2.0.2/30 interface=proton-de-253
/interface list member add list=WAN interface=proton-de-253
```

- **`allowed-address=0.0.0.0/0`**: any destination may go through this server. **`persistent-keepalive=25s`** keeps the tunnel alive through the ISP's NAT. **`mtu=1420`** leaves room for WireGuard's headers.
- **`/30` instead of Proton's `/32`**: it makes `10.2.0.1` (Proton's DNS) reachable through the tunnel automatically, with no extra route. With `/32`, the router's own DNS questions would leave through the ISP.
- **The WAN list** gives the tunnel the default NAT and firewall protection for free.
- Before creating anything, the script checks that the address is `10.2.0.2` and DNS `10.2.0.1`, that the name is free and that the server is not already used by another profile. Afterwards it checks that all four objects exist.

---

## 6. Checking that it works

> **In short:** run these after the first setup and after big changes. Each takes under a minute.

| Check | How | Expected |
|---|---|---|
| **Tunnel up** | `/interface wireguard peers print detail` and `/ping 10.2.0.1 count=3` | `last-handshake` a few seconds ago, rx/tx growing; ping replies |
| **Public IP** | On the laptop: `curl -m 5 ifconfig.me`, or the IP line in VPN Toggle | A Proton IP in the server's country |
| **DNS leak, router side** | `/ip dns print` and `/tool sniffer quick interface=ether1 port=53` | `servers: 10.2.0.1`, no dynamic servers; the sniffer stays **empty** |
| **DNS leak, device side** | **dnsleaktest.com** → Extended test | Only DNS servers in the VPN server's country; none from your ISP |
| **Kill switch** | On the laptop: `ping 8.8.8.8`. On the router: `/interface wireguard peers disable [find interface=proton-de-253]`, then `enable` again | While disabled: *Destination Host Unreachable*, `curl` fails. Nothing leaves with your real IP |
| **Adblock** | `:put [:resolve doubleclick.net]`, with the VPN on and off | `0.0.0.0` both times |

Replace `proton-de-253` with your active profile. What has been tested on real hardware so far is in [`TESTING.md`](../TESTING.md).

---

## 7. Troubleshooting

> **In short:** find out which layer is broken (tunnel, DNS, app) before changing anything. `ping 8.8.8.8` working while websites fail almost always means DNS.

| Symptom | Likely cause | Fix |
|---|---|---|
| Devices have no internet, the router does | Rule "VPN" on, no profile running (kill switch) | Turn the switch on in VPN Toggle, or `vpn-on` / `vpn-off`. |
| `ping 8.8.8.8` works, websites do not | DNS | `dig @192.168.88.1 wikipedia.org +short`. No answer: check `/ip dns print` (VPN on: `10.2.0.1`) and that the tunnel is up. |
| App: *No handshake from … yet* | That server is down, or its config was revoked at Proton | Connect to another server. If it keeps happening, download a fresh config. |
| App: *Cannot reach the MikroTik* | SSH without a key, or the laptop is on another network | `ssh -o BatchMode=yes admin@192.168.88.1 ":put ok"` must print `ok`; else redo quick-start step 2. Away from home: turn on the **Home tunnel** tab first. |
| Home tunnel on **at home**: no internet on the laptop | Two tunnels inside each other (Back To Home inside Proton); big packets no longer fit | Turn the Home tunnel off. It is only for when you are away. |
| Away, Home tunnel on: ping and DNS work, websites do not load | MTU too big for the mobile or hotel network | `nmcli connection modify bth-home wireguard.mtu 1280`, then turn the tunnel off and on. See [home-remote-access](https://github.com/ismajlb/home-remote-access). |
| Home tunnel tab: *Not set up* | No NetworkManager connection named `bth-home` | Create it as in [home-remote-access](https://github.com/ismajlb/home-remote-access), or set `VPN_HOME_TUNNEL` to your connection's name. |
| **Delete** is greyed out | The selected server is the connected one | Connect to another server or turn the VPN off first. |
| A download is not imported, no `import.log` | The watcher is not running | `systemctl --user status vpn-import.path`; run `install-laptop.sh` again (it must show `1/6 … 6/6`). |
| Import: *PRIV not found* | An OpenVPN (`.ovpn`) file, or an incomplete download | Download the **WireGuard** config at Proton. |
| Import: *Profile … already exists* | A new config for a server you already have under the same name (e.g. a new key) | Delete the old one in VPN Toggle, then move the file from `rejected/` back to `~/Downloads`. |
| `/import` stops with *already have … with such name* | `mikrotik-base.rsc` was run on a router that already has it | It is for a fresh router only. To update the scripts, import just `mikrotik-scripts.rsc` ([chapter 9](#updating)). |
| Duplicate rules or routes, flag `+` | The same commands were run twice | Remove by comment, e.g. `/routing rule remove [find comment="VPN"]`, never by number (numbers shift). |
| *Adlist* has far fewer than ~86,000 names | DNS cache too small | `/ip dns set cache-size=16384KiB`, then remove and re-add the adlist. |
| `bash: /system: No such file` | A RouterOS command typed in the laptop terminal | Wrap it: `ssh admin@192.168.88.1 "/system …"`. |

---

## 8. Security

> **In short:** the private keys in the `.conf` files are the only real secret. Keep them on the laptop and the router, nowhere else.

- **Never share a `.conf` file or paste it into a chat or a repository.** Anyone with its private key can use your Proton account. If one leaks, revoke that config at Proton and download a new one; with auto-import that is one download.
- **Commands that print keys:** `/interface wireguard print terse` and `/export show-sensitive`. To look at profiles, use `/interface wireguard print`, which hides them.
- **Files with keys:** `~/Documents/mikrotik/wg-*.conf` (kept at `chmod 600`) and router backups (`*.backup`). The repository's `.gitignore` keeps them out of git.
- **Backups:** `/system backup save` includes the keys, so treat the file as secret. `/export` hides them.
- **Router access:** the default firewall blocks DNS, SSH and WebFig from the WAN and from the tunnels. Check that `ether1` and every `proton-*` are in the WAN list: `/interface list member print`.
- **IPv6:** the tunnels carry only IPv4. If your ISP gives IPv6, check **test-ipv6.com**; if IPv6 works, turn it off on the router: `/ipv6 settings set disable-ipv6=yes`.
- **Worth doing:** a router user other than `admin` with SSH key only, and `/ip service disable telnet,ftp,api,api-ssl`.

---

## 9. Reference: files, commands, glossary

### Files on the laptop

| Path | What it is |
|---|---|
| `~/.local/bin/vpn-toggle.py` | The app. |
| `~/.local/bin/add-vpn-profile.sh` | Adds one `.conf` as a router profile. |
| `~/.local/bin/vpn-import.sh` | The auto-import. |
| `~/.config/systemd/user/vpn-import.path`, `.service` | Start the import when `~/Downloads` changes. |
| `~/.local/share/applications/vpn-toggle.desktop`, `~/.local/share/icons/vpn-*.svg` | Launcher and dock icons. |
| `~/Documents/mikrotik/` | Your data only: `wg-*.conf`, `import.log`, `removed/`, `rejected/`, router backups. |

### Updating

```bash
cd ~/removeadsonyoutube && git pull
cd laptop && bash install-laptop.sh                          # the desktop part
cd ../mikrotik && scp mikrotik-scripts.rsc admin@192.168.88.1: \
  && ssh admin@192.168.88.1 "/import file-name=mikrotik-scripts.rsc verbose=yes"   # the router scripts, if they changed
```

> [!TIP]
> **Optional: no copies.** Link the programs to the repository instead, so `git pull` is enough (then reopen the app):
>
> ```bash
> ln -sf ~/removeadsonyoutube/laptop/vpn-toggle.py      ~/.local/bin/vpn-toggle.py
> ln -sf ~/removeadsonyoutube/laptop/add-vpn-profile.sh ~/.local/bin/add-vpn-profile.sh
> ln -sf ~/removeadsonyoutube/laptop/vpn-import.sh      ~/.local/bin/vpn-import.sh
> ```
>
> Changes in the repository then reach the running app at once, and the folder must stay where it is. `install-laptop.sh` turns the links back into copies; run these lines again after it.

**Different router address or user?** Set `export VPN_ROUTER=user@ip` before running the scripts.

### Commands

| On the router | Purpose |
|---|---|
| `/system script run vpn-on` / `vpn-off` | VPN on / off |
| `:global vpnProfile "proton-de-253"; /system script run vpn-switch` | Switch server |
| `/interface wireguard print` | Profiles; `R` = active (keys hidden) |
| `/interface wireguard peers print detail` | Handshake, traffic |
| `/routing rule print` | `X` on "VPN" = VPN off |
| `/ip dns print` | Which DNS is used |
| `/ip dns adlist print` | Adblock list size |
| `/log print where message~"VPN"` | History of on/off and switches |
| `/system backup save name=backup-final` | Full backup (contains keys) |

| On the laptop | Purpose |
|---|---|
| `tail ~/Documents/mikrotik/import.log` | What auto-import did |
| `systemctl --user status vpn-import.path` | Is auto-import running |
| `~/.local/bin/vpn-import.sh` | Import what is in Downloads now |
| `curl -m 5 ifconfig.me` | Public IP |
| `dig @192.168.88.1 wikipedia.org +short` | Does the router's DNS answer |
| `ssh -o ControlPath=~/.ssh/cm-vpntoggle-%C -O check admin@192.168.88.1` | Is the app's shared SSH connection open |
| `ps -o rss,cmd -p "$(pgrep -f vpn-toggle.py)"` | RAM used by the app (KB) |
| `pkill -f vpn-toggle.py` | Close the app |
| `nmcli connection up bth-home` / `down` | Home tunnel on / off |
| `nmcli -g wireguard.mtu connection show bth-home` | Home tunnel MTU (should be 1280) |
| `ssh-keygen -R 192.168.88.1` | After replacing the router |

### Glossary

| Term | Meaning here |
|---|---|
| **Profile** | One Proton server on the router: a WireGuard interface named `proton-…` plus its peer, address and WAN membership. |
| **Peer** | The other end of a WireGuard tunnel: the Proton server, identified by its public key. |
| **Handshake** | The periodic key exchange of a working tunnel. Recent handshake = tunnel up. |
| **Kill switch** | Blocking LAN traffic when the tunnel is down, instead of sending it out unprotected. |
| **DNS leak** | DNS questions leaving outside the tunnel, so the ISP sees which sites you visit. |
| **Policy routing** | Choosing a route by a packet's source (here: the LAN) instead of only by its destination. |
| **Adlist** | RouterOS's built-in DNS blocklist; listed domains resolve to `0.0.0.0`. |
| **Shared SSH connection** | One SSH login reused for many commands (OpenSSH `ControlMaster`), which makes the app fast. |
