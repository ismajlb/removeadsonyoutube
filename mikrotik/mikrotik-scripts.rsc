# ==========================================================
#  Script-et e VPN-it (vpn-switch, vpn-on, vpn-off)
#  Perdoret nga mikrotik-base.rsc dhe per te perditesuar nje instalim ekzistues:
#    scp mikrotik-scripts.rsc admin@192.168.88.1:
#    ssh admin@192.168.88.1 "/import file-name=mikrotik-scripts.rsc verbose=yes"
# ==========================================================

/system script remove [find name=vpn-switch]
/system script remove [find name=vpn-on]
/system script remove [find name=vpn-off]

# vpn-switch: ndez profilin ne $vpnProfile (p.sh. "proton-de") dhe fik te tjeret.
# Rregulli "VPN" nuk fiket gjate nderrimit: kill switch-i bllokon trafikun per ato
# pak sekonda, keshtu qe asgje nuk del pa VPN.
/system script add name=vpn-switch source={
  :global vpnProfile
  :if ([:len [/interface wireguard find name=$vpnProfile]] = 0) do={
    :log error ("VPN: profili nuk ekziston: " . $vpnProfile)
    :error "profili nuk ekziston"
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

# vpn-on: ndez profilin e fundit te perdorur. Nese variabla s'ekziston (p.sh. pas restart-it),
# merr profilin qe eshte aktualisht i ndezur; nese asnje, te parin ne liste.
/system script add name=vpn-on source={
  :global vpnProfile
  :if ([:typeof $vpnProfile] = "nothing" || $vpnProfile = "" || [:len [/interface wireguard find name=$vpnProfile]] = 0) do={
    :local p [/interface wireguard find where name~"^proton-" and disabled=no]
    :if ([:len $p] = 0) do={ :set p [/interface wireguard find where name~"^proton-"] }
    :if ([:len $p] = 0) do={ :log error "VPN: asnje profil proton-*"; :error "asnje profil" }
    :set vpnProfile [/interface wireguard get ($p->0) name]
  }
  /system script run vpn-switch
}

# vpn-off: rregulli fiket SE PARI (perndryshe kill switch-i bllokon LAN-in), pastaj tunelet.
/system script add name=vpn-off source={
  /routing rule disable [find comment="VPN"]
  /ip dns set servers=1.1.1.1,8.8.8.8
  /ip dns cache flush
  /interface wireguard disable [find where name~"^proton-"]
  :log info "VPN OFF"
}
