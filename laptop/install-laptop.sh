#!/usr/bin/env bash
# Instalon pjesen e laptopit (Ubuntu/GNOME): VPN Toggle, add-vpn-profile.sh, ikonat dhe launcher-in.
# Ekzekutoje nga folderi ku ndodhen skedaret e nxjerre nga PDF-ja:
#    cd ~/vpn-kit && bash install-laptop.sh
# Mund te ekzekutohet sa here te duash (p.sh. per perditesim).
set -euo pipefail
cd "$(dirname "$0")"

need=(vpn-toggle.py add-vpn-profile.sh vpn-import.sh vpn-import.path vpn-import.service vpn-on.svg vpn-off.svg)
for f in "${need[@]}"; do
  [ -f "$f" ] || { echo "Mungon skedari: $f (nxirre nga PDF-ja, paneli Attachments)"; exit 1; }
done

echo "1/6 Kontrolloj GTK 4..."
if ! python3 -c "import gi; gi.require_version('Gtk','4.0'); from gi.repository import Gtk" 2>/dev/null; then
  echo "    GTK 4 mungon. Instaloje me:  sudo apt install python3-gi gir1.2-gtk-4.0"; exit 1
fi

echo "2/6 Kopjoj programet ne ~/.local/bin"
mkdir -p ~/.local/bin ~/Documents/mikrotik
install -m 755 vpn-toggle.py ~/.local/bin/vpn-toggle.py
install -m 755 add-vpn-profile.sh ~/.local/bin/add-vpn-profile.sh
install -m 755 vpn-import.sh ~/.local/bin/vpn-import.sh

echo "3/6 Kopjoj ikonat ne ~/.local/share/icons"
mkdir -p ~/.local/share/icons
install -m 644 vpn-on.svg vpn-off.svg ~/.local/share/icons/

echo "4/6 Krijoj launcher-in"
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/vpn-toggle.desktop <<EOF
[Desktop Entry]
Name=VPN Toggle
Exec=python3 $HOME/.local/bin/vpn-toggle.py
Icon=$HOME/.local/share/icons/vpn-on.svg
Type=Application
Terminal=false
StartupWMClass=com.mali.vpntoggle
EOF

echo "5/6 Aktivizoj importin automatik nga ~/Downloads (systemd --user)"
mkdir -p ~/.config/systemd/user
install -m 644 vpn-import.path vpn-import.service ~/.config/systemd/user/
if systemctl --user daemon-reload 2>/dev/null && systemctl --user enable --now vpn-import.path 2>/dev/null; then
  systemctl --user restart vpn-import.path 2>/dev/null || true
  echo "    OK: cdo konfigurim WireGuard qe shkarkon importohet vete."
else
  echo "    KUJDES: systemd --user nuk u aktivizua. Importi manual: ~/.local/bin/vpn-import.sh"
fi

echo "6/6 Testoj lidhjen SSH me MikroTik-un (pa password)..."
if ssh -o BatchMode=yes -o ConnectTimeout=5 "${VPN_ROUTER:-admin@192.168.88.1}" ":put ok" >/dev/null 2>&1; then
  echo "    OK: SSH me key punon."
  echo "    Importoj konfigurimet WireGuard qe jane tashme ne ~/Downloads..."
  ~/.local/bin/vpn-import.sh
  if [ -f ~/Documents/mikrotik/import.log ]; then tail -n 5 ~/Documents/mikrotik/import.log | sed 's/^/      /'; fi
else
  echo "    KUJDES: SSH pa password nuk punon ende. Shiko kapitullin 6, hapi B (SSH key)."
fi

pkill -f vpn-toggle.py 2>/dev/null || true
echo
echo "Gati. Shtyp Super, kerko 'VPN Toggle' dhe zgjidh 'Add to Favorites'."
echo "Per te shtuar nje server: shkarkoje nga Proton-i; importohet vete (log: ~/Documents/mikrotik/import.log)."
echo "Manualisht:  ~/.local/bin/add-vpn-profile.sh <skedari.conf> <kodi>"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "(Qe ta therrasesh vetem me emer: dil dhe hyr prape ne llogari, ose: export PATH=\"\$HOME/.local/bin:\$PATH\")";; esac
