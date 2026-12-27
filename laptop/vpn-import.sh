#!/usr/bin/env bash
# Automatically imports Proton WireGuard configs from ~/Downloads.
# Started by systemd (vpn-import.path) whenever ~/Downloads changes.
# Accepts any .conf that is a WireGuard config, whatever its name:
#   wg-AL-12.conf                         -> al-12   (profile proton-al-12)
#   Proton_VPN_Wireguard_City-AL-25.conf  -> al-25
# Other .conf files (not WireGuard) are left alone.
set -uo pipefail

SRC="$HOME/Downloads"
DST="$HOME/Documents/mikrotik"
ADD="$HOME/.local/bin/add-vpn-profile.sh"
LOG="$DST/import.log"
mkdir -p "$DST"

# only one import at a time (systemd may start it several times in a row)
exec 9>"$DST/.import.lock"
flock -n 9 || exit 0

note() {  # desktop notification + log
  echo "$(date '+%F %T')  $1 | $2" >> "$LOG"
  command -v notify-send >/dev/null && notify-send -a "VPN Toggle" -i network-vpn "$1" "$2" || true
}

is_wireguard() {  # has [Interface] PrivateKey and [Peer] PublicKey + Endpoint
  grep -qiE '^\s*PrivateKey\s*=' "$1" && grep -qiE '^\s*PublicKey\s*=' "$1" && grep -qiE '^\s*Endpoint\s*=' "$1"
}

code_from_name() {  # ...-AL-25.conf / wg-AL-25.conf / wg-ER-1.conf -> al-25, er-1 ; wg-CH.conf -> ch
  local n="${1%.conf}"
  local c
  c="$(sed -nE 's/.*(^|[^A-Za-z])([A-Za-z]{2})[-_#]?([0-9]+)$/\2-\3/p' <<<"$n")"
  [ -z "$c" ] && c="$(sed -nE 's/^wg-([A-Za-z]{2,3})$/\1/p' <<<"$n")"
  tr '[:upper:]' '[:lower:]' <<<"$c"
}

shopt -s nullglob nocaseglob
for f in "$SRC"/*.conf; do
  [ -f "$f" ] || continue
  is_wireguard "$f" || continue                                   # not WireGuard: leave it

  base="$(basename "$f")"
  clean="$(sed -E 's/ \([0-9]+\)\.conf$/.conf/I' <<<"$base")"     # "x (1).conf" -> "x.conf"
  code="$(code_from_name "$clean")"
  if [ -z "$code" ]; then
    note "VPN: country not found" "$base: the name must end in COUNTRY-NUMBER.conf (e.g. AL-25). Left in Downloads as .ignored"
    mv "$f" "$f.ignored"
    continue
  fi

  # one naming scheme for all: wg-AL-25.conf
  cc="${code%%-*}"; num="${code#*-}"; [ "$num" = "$code" ] && num=""
  clean="wg-${cc^^}${num:+-$num}.conf"

  dest="$DST/$clean"
  if [ -e "$dest" ]; then
    if cmp -s "$f" "$dest"; then
      rm -f "$f"
      note "VPN: already there" "$clean is already in ~/Documents/mikrotik."
      continue
    fi
    i=2; while [ -e "$DST/${clean%.conf} ($i).conf" ]; do i=$((i+1)); done
    dest="$DST/${clean%.conf} ($i).conf"            # different name, same code
  fi
  mv "$f" "$dest" && chmod 600 "$dest"

  if out="$("$ADD" "$dest" "$code" 2>&1)"; then
    note "VPN: new profile" "proton-$code added. Pick it in VPN Toggle."
  elif grep -q "already used by profile" <<<"$out"; then
    # same server already on the MikroTik: keep the file, VPN Toggle uses it for the name
    note "VPN: already on MikroTik" "$(basename "$dest"): $(grep -m1 'already used by profile' <<<"$out")"
  else
    # rejected (wrong address, name taken...): out of the main folder
    mkdir -p "$DST/rejected"
    mv "$dest" "$DST/rejected/"
    note "VPN: import failed" "$(basename "$dest") -> rejected/: $(head -n1 <<<"$out")"
  fi
done
