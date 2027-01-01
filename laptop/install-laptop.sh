#!/usr/bin/env bash
# Installs the desktop part (Ubuntu/GNOME): VPN Toggle, add-vpn-profile.sh, auto-import, icons and launcher.
# Run it from the folder that holds these files (the repo's laptop/ folder, or the files extracted from the PDF):
#    cd laptop && bash install-laptop.sh
# Safe to run again at any time (e.g. to update).
set -euo pipefail
cd "$(dirname "$0")"

need=(vpn-toggle.py vpn-tray.py add-vpn-profile.sh vpn-import.sh vpn-import.path vpn-import.service vpn-on.svg vpn-off.svg vpn-home.svg vpn-app.svg)
for f in "${need[@]}"; do
  [ -f "$f" ] || { echo "Missing file: $f (get it from the repo, or from the PDF's Attachments panel)"; exit 1; }
done

echo "1/6 Checking GTK 4..."
if ! python3 -c "import gi; gi.require_version('Gtk','4.0'); from gi.repository import Gtk" 2>/dev/null; then
  echo "    GTK 4 is missing. Install it with:  sudo apt install python3-gi gir1.2-gtk-4.0"; exit 1
fi

echo "2/6 Copying programs to ~/.local/bin"
mkdir -p ~/.local/bin ~/Documents/mikrotik
install -m 755 vpn-toggle.py ~/.local/bin/vpn-toggle.py
install -m 755 vpn-tray.py ~/.local/bin/vpn-tray.py
install -m 755 add-vpn-profile.sh ~/.local/bin/add-vpn-profile.sh
install -m 755 vpn-import.sh ~/.local/bin/vpn-import.sh

echo "3/6 Copying icons to ~/.local/share/icons"
mkdir -p ~/.local/share/icons
install -m 644 vpn-on.svg vpn-off.svg vpn-home.svg vpn-app.svg ~/.local/share/icons/

echo "4/6 Creating the launcher"
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/vpn-toggle.desktop <<EOF
[Desktop Entry]
Name=VPN Toggle
Exec=python3 $HOME/.local/bin/vpn-toggle.py
Icon=$HOME/.local/share/icons/vpn-app.svg
Type=Application
Terminal=false
StartupWMClass=com.mali.vpntoggle
EOF

echo "5/6 Enabling auto-import from ~/Downloads (systemd --user)"
mkdir -p ~/.config/systemd/user
install -m 644 vpn-import.path vpn-import.service ~/.config/systemd/user/
if systemctl --user daemon-reload 2>/dev/null && systemctl --user enable --now vpn-import.path 2>/dev/null; then
  systemctl --user restart vpn-import.path 2>/dev/null || true
  echo "    OK: every WireGuard config you download is imported automatically."
else
  echo "    WARNING: systemd --user could not be enabled. Manual import: ~/.local/bin/vpn-import.sh"
fi

echo "6/6 Testing passwordless SSH to the MikroTik..."
if ssh -o BatchMode=yes -o ConnectTimeout=5 "${VPN_ROUTER:-admin@192.168.88.1}" ":put ok" >/dev/null 2>&1; then
  echo "    OK: SSH with key works."
  echo "    Importing WireGuard configs already in ~/Downloads..."
  ~/.local/bin/vpn-import.sh
  if [ -f ~/Documents/mikrotik/import.log ]; then tail -n 5 ~/Documents/mikrotik/import.log | sed 's/^/      /'; fi
else
  echo "    WARNING: passwordless SSH does not work yet. See chapter 6, step B (SSH key)."
fi

mkdir -p ~/.config/autostart
cat > ~/.config/autostart/com.mali.vpntray.desktop <<EOF
[Desktop Entry]
Name=VPN Toggle tray
Exec=python3 $HOME/.local/bin/vpn-tray.py
Icon=$HOME/.local/share/icons/vpn-off.svg
Type=Application
Terminal=false
X-GNOME-Autostart-enabled=true
EOF
pkill -f vpn-tray.py 2>/dev/null || true
nohup python3 ~/.local/bin/vpn-tray.py >/dev/null 2>&1 &

pkill -f vpn-toggle.py 2>/dev/null || true
echo
echo "Done. Press Super, search for 'VPN Toggle' and choose 'Add to Favorites'."
echo "To add a server: download it from Proton; it is imported automatically (log: ~/Documents/mikrotik/import.log)."
echo "Manually:  ~/.local/bin/add-vpn-profile.sh <file.conf> <code>"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "(To call it by name only: log out and back in, or: export PATH=\"\$HOME/.local/bin:\$PATH\")";; esac
