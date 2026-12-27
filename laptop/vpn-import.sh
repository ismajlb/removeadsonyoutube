#!/usr/bin/env bash
# Importon automatikisht konfigurimet WireGuard te Proton-it nga ~/Downloads.
# E nis systemd (vpn-import.path) sa here ndryshon ~/Downloads.
# Pranon cdo .conf qe eshte konfigurim WireGuard, me cfaredo emri:
#   wg-AL-12.conf                         -> al-12   (profili proton-al-12)
#   Proton_VPN_Wireguard_Qyteti-AL-25.conf -> al-25
# .conf-et e tjera (jo WireGuard) nuk preken.
set -uo pipefail

SRC="$HOME/Downloads"
DST="$HOME/Documents/mikrotik"
ADD="$HOME/.local/bin/add-vpn-profile.sh"
LOG="$DST/import.log"
mkdir -p "$DST"

# vetem nje import njeheresh (systemd mund ta nise disa here rresht)
exec 9>"$DST/.import.lock"
flock -n 9 || exit 0

note() {  # njoftim ne desktop + log
  echo "$(date '+%F %T')  $1 | $2" >> "$LOG"
  command -v notify-send >/dev/null && notify-send -a "VPN Toggle" -i network-vpn "$1" "$2" || true
}

is_wireguard() {  # a ka [Interface] PrivateKey dhe [Peer] PublicKey + Endpoint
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
  is_wireguard "$f" || continue                                   # jo WireGuard: lere

  base="$(basename "$f")"
  clean="$(sed -E 's/ \([0-9]+\)\.conf$/.conf/I' <<<"$base")"     # "x (1).conf" -> "x.conf"
  code="$(code_from_name "$clean")"
  if [ -z "$code" ]; then
    note "VPN: s'e gjeta shtetin" "$base: emri duhet te mbaroje me SHTETI-NUMRI.conf (p.sh. AL-25). E lashe ne Downloads si .ignored"
    mv "$f" "$f.ignored"
    continue
  fi

  # emer i njejte per te gjithe: wg-AL-25.conf
  cc="${code%%-*}"; num="${code#*-}"; [ "$num" = "$code" ] && num=""
  clean="wg-${cc^^}${num:+-$num}.conf"

  dest="$DST/$clean"
  if [ -e "$dest" ]; then
    if cmp -s "$f" "$dest"; then
      rm -f "$f"
      note "VPN: ekziston" "$clean eshte tashme ne ~/Documents/mikrotik."
      continue
    fi
    i=2; while [ -e "$DST/${clean%.conf} ($i).conf" ]; do i=$((i+1)); done
    dest="$DST/${clean%.conf} ($i).conf"            # emer tjeter, por i njejti kod
  fi
  mv "$f" "$dest" && chmod 600 "$dest"

  if out="$("$ADD" "$dest" "$code" 2>&1)"; then
    note "VPN: profil i ri" "proton-$code u shtua. Zgjidhe te VPN Toggle."
  elif grep -q "perdoret tashme" <<<"$out"; then
    # i njejti server eshte tashme ne MikroTik: skedarin e mbajme, VPN Toggle e perdor per emrin
    note "VPN: tashme ne MikroTik" "$(basename "$dest"): $(grep -m1 'perdoret tashme' <<<"$out")"
  else
    # i refuzuar (adrese e gabuar, emer i zene...): jashte folderit kryesor
    mkdir -p "$DST/rejected"
    mv "$dest" "$DST/rejected/"
    note "VPN: importi deshtoi" "$(basename "$dest") -> rejected/: $(head -n1 <<<"$out")"
  fi
done
