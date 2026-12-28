# Test status

What has been tried on real hardware, and what only in simulation.
Real hardware: MikroTik cAP ax, RouterOS 7.19.4, Ubuntu (GNOME) laptop.

✅ real device · 🧪 simulation only · ⏳ not tested yet

| Part | Status | How it was tested |
|---|---|---|
| Tunnel, kill switch, DNS leak, adlist (Albanian server) | ✅ | Handshake and traffic; dnsleaktest.com showed only Proton servers; sniffer on `ether1` port 53 stayed empty; disabling the peer gave *Destination Host Unreachable*; `doubleclick.net` → `0.0.0.0` with the VPN on and off |
| `mikrotik-scripts.rsc` (vpn-switch / vpn-on / vpn-off) | ✅ | Imported on the existing router; switching DE → AL → NL shown in the router log |
| `add-vpn-profile.sh` | ✅ | Profiles created from real configs (DE, NL, AL, DK); duplicates refused (same name, and same server under another code) |
| `add-vpn-profile.sh`: 4-object check after creating | 🧪 | Simulated router, including a half-created profile |
| `install-laptop.sh` (6 steps) | ✅ | GTK 4, files, launcher, systemd unit, SSH with key, first import |
| Auto-import (`vpn-import.sh` + `vpn-import.path`) | ✅ | Both naming schemes (`wg-AL-58.conf`, `Proton_VPN_Wireguard_…-AL-25.conf`); a server already on the router recognised by public key; configs downloaded later imported by the watcher on their own (AL-40, AL-54, DK-86) |
| Auto-import through linked scripts (`~/.local/bin` → repository) | ✅ | `wg-DK-86.conf` downloaded from Proton, imported within seconds |
| VPN Toggle: server list from the folder, import on select, Delete | ✅ | All servers listed with names from their files; Delete removed servers from the router and moved their files to `removed/` |
| VPN Toggle: shared SSH connection | ✅ | Measured `:put ok`: 0.019 s through the shared connection vs 0.114 s plain SSH |
| VPN Toggle: fallback to plain SSH if the router refuses the shared connection | 🧪 | Simulated refusal |
| VPN Toggle: handshake polling after a switch, fewer public-IP checks | 🧪 | Simulated slow router: refresh ~1.2 s → ~0.1 s; status turns green only after the new handshake; "no handshake" warning after 8 s |
| VPN Toggle: select, Connect and Delete as separate actions | 🧪 | Simulated: deleting a server while connected to another one, Connect to a new (· new) server, Delete greyed out for the connected server. |
| VPN Toggle: `cairo` renderer | ✅ | Measured on the laptop: 137 MB RSS with the default GPU renderer, 79 MB with `cairo` (PSS before: 50 MB) |
| VPN Toggle: warnings for inconsistent router state | 🧪 | Both cases simulated |
| English version of the messages | 🧪 | Only text changed; re-tested with a simulated router and GTK |
| VPN Toggle: Home tunnel tab (`bth-home`) | ✅ | On a 4G hotspot: switch on → handshake, `ping 192.168.88.1`, SSH to the router, HTTPS after setting MTU 1280; Proton tab unaffected by switching it |
| VPN Toggle: Devices tab | ✅ | MikroTik → Proton, phone and laptop listed with their last handshake; RouterOS's own unnamed peer hidden |
| VPN Toggle: three tabs | ✅ | Proton VPN, Home tunnel and Devices on the real laptop; one refresh updates all three |
| `mikrotik-base.rsc` on a freshly reset router | ⏳ | Same commands that work on the real router, but the full import on a clean device has not been tried |
| DNS leak test with a non-Albanian server | ⏳ | Expected: DNS servers in that server's country |
