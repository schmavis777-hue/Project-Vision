#!/usr/bin/env bash
# ============================================================================
#  Vision – Server-Installation für Debian/Ubuntu (ohne Desktop)
#  Macht aus einem alten Laptop einen Vision-Server, der rund um die Uhr läuft.
#
#  Aufruf (im entpackten/geklonten Vision-Ordner):   sudo ./scripts/install-server.sh
# ============================================================================
set -euo pipefail

C="\033[96m"; G="\033[92m"; Y="\033[93m"; R="\033[91m"; B="\033[1m"; N="\033[0m"
say()  { echo -e "${C}▸${N} $*"; }
ok()   { echo -e "${G}✓${N} $*"; }
warn() { echo -e "${Y}!${N} $*"; }

if [[ $EUID -ne 0 ]]; then
  echo -e "${R}Bitte mit sudo starten / please run with sudo:${N}  sudo $0"; exit 1
fi

SRC="$(cd "$(dirname "$0")/.." && pwd)"
RUN_USER="${SUDO_USER:-vision}"
APP=/opt/vision
echo -e "\n${C}${B}   VISION – SERVER SETUP${N}\n"

# ---------------------------------------------------------------- 1) Pakete
say "Installiere Systempakete / installing system packages …"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv python3-pip ffmpeg avahi-daemon ca-certificates curl >/dev/null
ok "Systempakete"

# cloudflared: damit Vision von aussen ANGERUFEN werden kann (Telefon, gratis, kein Konto nötig)
if ! command -v cloudflared >/dev/null; then
  ARCH="$(dpkg --print-architecture)"
  if curl -fsSL -o /tmp/cloudflared.deb "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${ARCH}.deb" \
     && dpkg -i /tmp/cloudflared.deb >/dev/null; then
    ok "cloudflared (für Telefon / for phone calls)"
  else
    warn "cloudflared nicht installiert – Vision kann dich anrufen, aber nicht angerufen werden"
  fi
  rm -f /tmp/cloudflared.deb
fi

# ---------------------------------------------------------------- 2) Benutzer + Programm
if ! id "$RUN_USER" &>/dev/null; then
  useradd --system --create-home --shell /usr/sbin/nologin "$RUN_USER"
fi
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"
mkdir -p "$APP"
rsync -a --delete --exclude .git --exclude .venv "$SRC/" "$APP/src/" 2>/dev/null || { rm -rf "$APP/src"; cp -r "$SRC" "$APP/src"; rm -rf "$APP/src/.git" "$APP/src/.venv"; }
python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install -q --upgrade pip
say "Installiere Vision (2–5 Minuten) / installing Vision (2–5 minutes) …"
# Server braucht keine Desktop-Pakete; Sprache (Stimme + Erkennung) für Handy & Telegram schon
"$APP/.venv/bin/pip" install -q "$APP/src[docs]" edge-tts faster-whisper "av<19"
chown -R "$RUN_USER":"$RUN_USER" "$APP"
ln -sf "$APP/.venv/bin/vision" /usr/local/bin/vision
ok "Vision installiert in $APP"

# ---------------------------------------------------------------- 3) Laptop: nie schlafen, Deckel zu = weiterlaufen
say "Laptop-Einstellungen: kein Ruhezustand, Deckel zu = weiterlaufen …"
mkdir -p /etc/systemd/logind.conf.d
cat > /etc/systemd/logind.conf.d/vision.conf <<CONF
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
IdleAction=ignore
CONF
systemctl mask -q sleep.target suspend.target hibernate.target hybrid-sleep.target
systemctl restart systemd-logind || true
# Bildschirm nach 1 Minute aus (spart Strom, Laptop läuft weiter)
if ! grep -q "consoleblank" /etc/default/grub 2>/dev/null; then
  sed -i 's/^GRUB_CMDLINE_LINUX_DEFAULT="\(.*\)"/GRUB_CMDLINE_LINUX_DEFAULT="\1 consoleblank=60"/' /etc/default/grub 2>/dev/null && update-grub >/dev/null 2>&1 || true
fi
ok "Ruhezustand aus, Deckel kann zu"

# ---------------------------------------------------------------- 4) Firewall (falls aktiv)
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow 8766/tcp comment "Vision (Handy + PC)" >/dev/null && ok "Firewall: Port 8766 offen"
fi

# ---------------------------------------------------------------- 5) Einrichtung (API-Keys usw.)
echo -e "\n${B}Jetzt die Einrichtung / now the setup:${N}"
sudo -u "$RUN_USER" -H env VISION_ROLE=server "$APP/.venv/bin/vision" setup </dev/tty || true
sudo -u "$RUN_USER" -H "$APP/.venv/bin/python" - <<'PY'
from vision.config import set_env
set_env("VISION_ROLE", "server"); set_env("VISION_PHONE", "1")
PY
# Autostart-Eintrag aus dem Assistenten ist auf einem Server überflüssig
rm -f "$RUN_HOME/.config/autostart/vision.desktop"

# ---------------------------------------------------------------- 6) Systemdienst
cat > /etc/systemd/system/vision.service <<UNIT
[Unit]
Description=Vision AI assistant (server)
After=network-online.target
Wants=network-online.target

[Service]
User=$RUN_USER
Environment=VISION_ROLE=server
ExecStart=$APP/.venv/bin/vision server
Restart=always
RestartSec=5
# etwas Schutz
NoNewPrivileges=true
ProtectSystem=full
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now vision.service
sleep 4
systemctl is-active --quiet vision.service && ok "Dienst läuft / service running" || warn "Dienst startet nicht – Log: journalctl -u vision -e"

# ---------------------------------------------------------------- 7) Kopplungsdaten
echo -e "\n${C}${B}   FERTIG / DONE${N}\n"
sudo -u "$RUN_USER" -H env VISION_ROLE=server "$APP/.venv/bin/vision" server code || true
IP=$(hostname -I | awk '{print $1}')
echo -e "\n${B}💻 PC koppeln / pair your PC:${N} am PC eingeben / run on your PC:  ${C}vision connect <PC-Code von oben>${N}"
echo -e "${B}📱 Handy / phone:${N} QR-Code oben scannen / scan the QR code above"
echo -e "${B}📞 Telefon / phone calls:${N} ${C}sudo -u $RUN_USER vision call${N}  (Status)  ·  ${C}sudo -u $RUN_USER vision call test${N}  (Vision ruft dich an)"
echo -e "\nNützlich / useful:"
echo -e "  Status:          ${C}systemctl status vision${N}"
echo -e "  Log:             ${C}journalctl -u vision -f${N}"
echo -e "  Code anzeigen:   ${C}sudo -u $RUN_USER vision server code${N}"
echo -e "  Einstellungen:   ${C}sudo -u $RUN_USER vision setup${N}  (danach: sudo systemctl restart vision)"
echo -e "  Laptop-IP:       ${C}$IP${N}  – tipp: im Router fest vergeben (DHCP-Reservierung)\n"
