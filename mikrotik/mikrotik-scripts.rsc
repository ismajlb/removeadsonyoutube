# ==========================================================
#  VPN scripts (vpn-switch, vpn-on, vpn-off)
#  Imported by mikrotik-base.rsc, and used to update an existing install:
#    scp mikrotik-scripts.rsc admin@192.168.88.1:
#    ssh admin@192.168.88.1 "/import file-name=mikrotik-scripts.rsc verbose=yes"
# ==========================================================

/system script remove [find name=vpn-switch]
/system script remove [find name=vpn-on]
/system script remove [find name=vpn-off]

# vpn-switch: enables the profile in $vpnProfile (e.g. "proton-de") and disables the others.
# The "VPN" rule stays enabled while switching: the kill switch blocks traffic for those
# few seconds, so nothing leaves without the VPN.
/system script add name=vpn-switch source={
  :global vpnProfile
  :if ([:len [/interface wireguard find name=$vpnProfile]] = 0) do={
    :log error ("VPN: profile does not exist: " . $vpnProfile)
    :error "profile does not exist"
  }
  /interface wireguard disable [find where name~"^proton-" and name!=$vpnProfile]
  /interface wireguard enable [find name=$vpnProfile]
  :if ([:len [/ip route find routing-table=proton dst-address=0.0.0.0/0]] = 0) do={
    /ip route add dst-address=0.0.0.0/0 gateway=$vpnProfile routing-table=proton comment="Proton default"
  } else={
    /ip route set [find routing-table=proton dst-address=0.0.0.0/0] gateway=$vpnProfile
  }
  /ip dns set servers=10.2.0.1
  /ip dns cache flush
  /routing rule enable [find comment="VPN"]
  :log info ("VPN ON: " . $vpnProfile)
}

# vpn-on: enables the last used profile. If the variable is not set (e.g. after a reboot),
# it takes the profile that is currently enabled; if none, the first one in the list.
/system script add name=vpn-on source={
  :global vpnProfile
  :if ([:typeof $vpnProfile] = "nothing" || $vpnProfile = "" || [:len [/interface wireguard find name=$vpnProfile]] = 0) do={
    :local p [/interface wireguard find where name~"^proton-" and disabled=no]
    :if ([:len $p] = 0) do={ :set p [/interface wireguard find where name~"^proton-"] }
    :if ([:len $p] = 0) do={ :log error "VPN: no proton-* profile"; :error "no profile" }
    :set vpnProfile [/interface wireguard get ($p->0) name]
  }
  /system script run vpn-switch
}

# vpn-off: the rule is disabled FIRST (otherwise the kill switch blocks the LAN), then the tunnels.
/system script add name=vpn-off source={
  /routing rule disable [find comment="VPN"]
  /ip dns set servers=1.1.1.1,8.8.8.8
  /ip dns cache flush
  /interface wireguard disable [find where name~"^proton-"]
  :log info "VPN OFF"
}
