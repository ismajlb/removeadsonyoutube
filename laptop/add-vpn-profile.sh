#!/usr/bin/env bash
# Shton nje profil VPN (shtet/server) ne MikroTik nga nje .conf WireGuard i Proton-it.
# Perdorimi:  add-vpn-profile.sh <skedari.conf> <kodi>     p.sh.  add-vpn-profile.sh wg-NL-897.conf nl
set -euo pipefail
ROUTER="${VPN_ROUTER:-admin@192.168.88.1}"   # ndryshoje me: export VPN_ROUTER=user@ip
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=5 "$ROUTER")

if [ $# -ne 2 ]; then
  echo "Perdorimi: $0 <skedari.conf> <kodi>   (p.sh. uk, de, al-12)"; exit 1
fi
CONF="$1"
CODE="$(echo "$2" | tr '[:upper:]' '[:lower:]')"
NAME="proton-$CODE"

[ -f "$CONF" ] || { echo "Skedari nuk ekziston: $CONF"; exit 1; }
[[ "$CODE" =~ ^[a-z0-9][a-z0-9-]{1,14}$ ]] || { echo "Kodi duhet te jete 2-15 shkronja, shifra ose - (p.sh. uk, al-12)"; exit 1; }

val() { sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$CONF" | head -n1 | tr -d '\r'; }
PRIV="$(val PrivateKey)"
PUB="$(val PublicKey)"
ENDPOINT="$(val Endpoint)"
ADDR="$(val Address)"
DNS="$(val DNS)"
EP_IP="${ENDPOINT%:*}"
EP_PORT="${ENDPOINT##*:}"

for v in PRIV PUB EP_IP EP_PORT; do
  [ -n "${!v}" ] || { echo "Nuk u gjet $v ne $CONF (a eshte .conf WireGuard, jo .ovpn?)"; exit 1; }
done

case "$ADDR" in 10.2.0.2/*) ;; *) echo "KUJDES: Address eshte '$ADDR' (pritej 10.2.0.2/32). Ndalova."; exit 1;; esac
[ "${DNS%%,*}" = "10.2.0.1" ] || { echo "KUJDES: DNS eshte '$DNS' (pritej 10.2.0.1). Ndalova."; exit 1; }

# --- Kontrolli 1: a ekziston profili me kete emer? (lista e plote e profileve, rresht pas rreshti)
PROFILES="$("${SSH[@]}" ':foreach i in=[/interface wireguard find where name~"^proton-"] do={:put [/interface wireguard get $i name]}' | tr -d '\r')"
if grep -qx -- "$NAME" <<<"$PROFILES"; then
  echo "Profili $NAME ekziston tashme. Nuk shtova asgje."
  echo "Per ta zevendesuar: hiqe me komandat e kapitullit 8 ('Hiq nje shtet'), pastaj ekzekuto prape."
  exit 1
fi

# --- Kontrolli 2: a perdoret ky server/.conf tashme nga nje profil tjeter?
PEERS="$("${SSH[@]}" ':foreach p in=[/interface wireguard peers find where interface~"^proton-"] do={:put ([/interface wireguard peers get $p interface] . " " . [/interface wireguard peers get $p public-key])}' | tr -d '\r')"
USED_BY="$(awk -v k="$PUB" '$2==k {print $1}' <<<"$PEERS" | head -n1)"
if [ -n "$USED_BY" ]; then
  echo "Ky .conf (i njejti server) perdoret tashme nga profili $USED_BY. Nuk shtova asgje."
  echo "Nje .conf = nje profil. Per nje emer tjeter, hiq $USED_BY dhe shtoje prape me kodin e ri."
  exit 1
fi

echo "Duke shtuar $NAME  ->  $EP_IP:$EP_PORT"
"${SSH[@]}" "\
/interface wireguard add name=$NAME mtu=1420 private-key=\"$PRIV\" disabled=yes comment=\"Proton $CODE\"; \
/interface wireguard peers add interface=$NAME public-key=\"$PUB\" endpoint-address=$EP_IP endpoint-port=$EP_PORT allowed-address=0.0.0.0/0 persistent-keepalive=25s; \
/ip address add address=10.2.0.2/30 interface=$NAME; \
/interface list member add list=WAN interface=$NAME"

# --- Verifikim: saktesisht 1 interfejs, 1 peer, 1 adrese, 1 anetaresi WAN
CHECK="$("${SSH[@]}" ":put ([:len [/interface wireguard find name=$NAME]] . \",\" . [:len [/interface wireguard peers find interface=$NAME]] . \",\" . [:len [/ip address find interface=$NAME]] . \",\" . [:len [/interface list member find interface=$NAME]])" | tr -d '\r')"
if [ "$CHECK" != "1,1,1,1" ]; then
  echo "GABIM: profili $NAME nuk u krijua sakte (interfejs,peer,adrese,WAN = $CHECK; pritej 1,1,1,1)."
  echo "Hiqe me komandat e kapitullit 8 ('Hiq nje shtet') dhe provo prape."
  exit 1
fi

echo "U shtua. Profilet ne MikroTik:"
"${SSH[@]}" ':foreach i in=[/interface wireguard find where name~"^proton-"] do={:put [/interface wireguard get $i name]}'
