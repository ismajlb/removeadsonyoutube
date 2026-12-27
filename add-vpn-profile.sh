#!/usr/bin/env bash
# Adds a VPN profile (one Proton server) to the MikroTik from a Proton WireGuard .conf.
# Usage:  add-vpn-profile.sh <file.conf> <code>     e.g.  add-vpn-profile.sh wg-NL-897.conf nl-897
set -euo pipefail
ROUTER="${VPN_ROUTER:-admin@192.168.88.1}"   # override with: export VPN_ROUTER=user@ip
# Reuse VPN Toggle's shared SSH connection if it is open (faster); otherwise plain SSH.
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=5)
MUX_OPTS=(-o "ControlPath=$HOME/.ssh/cm-vpntoggle-%C" -o ControlMaster=no)
rssh() {
  local rc=0
  ssh "${SSH_OPTS[@]}" "${MUX_OPTS[@]}" "$ROUTER" "$@" || rc=$?
  if [ "$rc" -eq 255 ]; then      # SSH-level failure (e.g. shared connection refused): retry plain
    rc=0; ssh "${SSH_OPTS[@]}" -o ControlPath=none "$ROUTER" "$@" || rc=$?
  fi
  return "$rc"
}

if [ $# -ne 2 ]; then
  echo "Usage: $0 <file.conf> <code>   (e.g. uk, de, al-12)"; exit 1
fi
CONF="$1"
CODE="$(echo "$2" | tr '[:upper:]' '[:lower:]')"
NAME="proton-$CODE"

[ -f "$CONF" ] || { echo "File not found: $CONF"; exit 1; }
[[ "$CODE" =~ ^[a-z0-9][a-z0-9-]{1,14}$ ]] || { echo "The code must be 2-15 lowercase letters, digits or - (e.g. uk, al-12)"; exit 1; }

val() { sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$CONF" | head -n1 | tr -d '\r'; }
PRIV="$(val PrivateKey)"
PUB="$(val PublicKey)"
ENDPOINT="$(val Endpoint)"
ADDR="$(val Address)"
DNS="$(val DNS)"
EP_IP="${ENDPOINT%:*}"
EP_PORT="${ENDPOINT##*:}"

for v in PRIV PUB EP_IP EP_PORT; do
  [ -n "${!v}" ] || { echo "$v not found in $CONF (is it a WireGuard .conf, not an .ovpn?)"; exit 1; }
done

case "$ADDR" in 10.2.0.2/*) ;; *) echo "WARNING: Address is '$ADDR' (expected 10.2.0.2/32). Stopped."; exit 1;; esac
[ "${DNS%%,*}" = "10.2.0.1" ] || { echo "WARNING: DNS is '$DNS' (expected 10.2.0.1). Stopped."; exit 1; }

# --- Check 1: does a profile with this name already exist? (full list of profiles, one per line)
PROFILES="$(rssh ':foreach i in=[/interface wireguard find where name~"^proton-"] do={:put [/interface wireguard get $i name]}' | tr -d '\r')"
if grep -qx -- "$NAME" <<<"$PROFILES"; then
  echo "Profile $NAME already exists. Nothing was added."
  echo "To replace it: remove it (VPN Toggle -> Delete, or chapter 8 'Remove a server'), then run this again."
  exit 1
fi

# --- Check 2: is this server/.conf already used by another profile?
PEERS="$(rssh ':foreach p in=[/interface wireguard peers find where interface~"^proton-"] do={:put ([/interface wireguard peers get $p interface] . " " . [/interface wireguard peers get $p public-key])}' | tr -d '\r')"
USED_BY="$(awk -v k="$PUB" '$2==k {print $1}' <<<"$PEERS" | head -n1)"
if [ -n "$USED_BY" ]; then
  echo "This .conf (same server) is already used by profile $USED_BY. Nothing was added."
  echo "One .conf = one profile. To use another name, remove $USED_BY and add it again with the new code."
  exit 1
fi

echo "Adding $NAME  ->  $EP_IP:$EP_PORT"
rssh "\
/interface wireguard add name=$NAME mtu=1420 private-key=\"$PRIV\" disabled=yes comment=\"Proton $CODE\"; \
/interface wireguard peers add interface=$NAME public-key=\"$PUB\" endpoint-address=$EP_IP endpoint-port=$EP_PORT allowed-address=0.0.0.0/0 persistent-keepalive=25s; \
/ip address add address=10.2.0.2/30 interface=$NAME; \
/interface list member add list=WAN interface=$NAME"

# --- Verify: exactly 1 interface, 1 peer, 1 address, 1 WAN membership
CHECK="$(rssh ":put ([:len [/interface wireguard find name=$NAME]] . \",\" . [:len [/interface wireguard peers find interface=$NAME]] . \",\" . [:len [/ip address find interface=$NAME]] . \",\" . [:len [/interface list member find interface=$NAME]])" | tr -d '\r')"
if [ "$CHECK" != "1,1,1,1" ]; then
  echo "ERROR: profile $NAME was not created correctly (interface,peer,address,WAN = $CHECK; expected 1,1,1,1)."
  echo "Remove it (chapter 8, 'Remove a server') and try again."
  exit 1
fi

echo "Added. Profiles on the MikroTik:"
rssh ':foreach i in=[/interface wireguard find where name~"^proton-"] do={:put [/interface wireguard get $i name]}'
