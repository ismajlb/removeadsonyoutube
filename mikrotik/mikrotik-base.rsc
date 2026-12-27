# ==========================================================
#  Proton VPN on MikroTik - base configuration (no profiles)
#  For a device with the default config ("defconf"): bridge 192.168.88.1/24,
#  DHCP server, DHCP client on ether1, LAN/WAN lists, default firewall.
#  Profiles (servers) are added later from the laptop with add-vpn-profile.sh.
#
#    scp mikrotik-base.rsc mikrotik-scripts.rsc admin@192.168.88.1:
#    ssh admin@192.168.88.1 "/import file-name=mikrotik-base.rsc verbose=yes"
# ==========================================================

# 1. Policy routing + kill switch
#    The "VPN" rule is created DISABLED: vpn-switch enables it once a profile exists.
/routing table add name=proton fib
/routing rule add dst-address=192.168.0.0/16 action=lookup-only-in-table table=main comment="Local LAN"
/routing rule add src-address=192.168.88.0/24 action=lookup-only-in-table table=proton comment="VPN" disabled=yes

# 2. DNS without leaks
/ip dhcp-client set [find interface=ether1] use-peer-dns=no
/ip dns set servers=1.1.1.1,8.8.8.8 allow-remote-requests=yes cache-size=16384KiB
/ip dhcp-server network set [find address="192.168.88.0/24"] dns-server=192.168.88.1
/ip firewall nat add chain=dstnat in-interface=bridge protocol=udp dst-port=53 action=redirect to-ports=53 comment="Force DNS udp"
/ip firewall nat add chain=dstnat in-interface=bridge protocol=tcp dst-port=53 action=redirect to-ports=53 comment="Force DNS tcp"
/ip firewall filter add chain=forward in-interface=bridge protocol=tcp dst-port=853 action=reject comment="Block DoT"

# 3. Adblock (works with and without VPN)
/ip dns adlist add url=https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts ssl-verify=no

# 4. Scripts vpn-switch / vpn-on / vpn-off
/import file-name=mikrotik-scripts.rsc
