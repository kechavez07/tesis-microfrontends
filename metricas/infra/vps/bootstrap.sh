#!/usr/bin/env bash
# Preparación única del VPS (Ubuntu 24.04 LTS). Ejecutar como root una sola vez.
set -euo pipefail
DEPLOY_PUBKEY="${1:?uso: bootstrap.sh '<clave pública ssh de GitHub Actions>'}"

apt-get update && apt-get -y upgrade
apt-get install -y ca-certificates curl ufw fail2ban unattended-upgrades age jq
curl -fsSL https://get.docker.com | sh

# Usuario de despliegue: sin contraseña, solo puede ejecutar deploy.sh por SSH
id deploy >/dev/null 2>&1 || useradd -m -s /bin/bash deploy
usermod -aG docker deploy          # ojo: grupo docker ≈ root. Por eso la clave va restringida abajo.
install -d -o deploy -g deploy -m 750 /opt/plataforma/{releases,bin,backups,secrets}
chmod 700 /opt/plataforma/secrets
install -d -o deploy -m 700 /home/deploy/.ssh
echo "command=\"/opt/plataforma/bin/ssh-entrada.sh\",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty ${DEPLOY_PUBKEY}" \
  > /home/deploy/.ssh/authorized_keys
chown deploy /home/deploy/.ssh/authorized_keys && chmod 600 /home/deploy/.ssh/authorized_keys

# SSH endurecido. En Ubuntu, /etc/ssh/sshd_config.d/*.conf se lee ANTES que sshd_config y la primera
# coincidencia gana (muchos VPS traen 50-cloud-init.conf con PasswordAuthentication yes): por eso se usa
# un archivo propio con prefijo 00-.
# Antes de desactivar contraseñas, comprueba que root (o tu usuario) ya entra con clave: si no, te quedarías fuera.
if [ ! -s /root/.ssh/authorized_keys ] && ! grep -qs . /home/*/.ssh/authorized_keys 2>/dev/null; then
  echo "ALTO: ningún usuario administrador tiene clave SSH. Añade la tuya y vuelve a ejecutar." >&2; exit 1
fi
cat > /etc/ssh/sshd_config.d/00-plataforma.conf <<'S'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
S
sshd -t && systemctl reload ssh

# Firewall. Docker publica puertos saltándose ufw: por eso SOLO edge-proxy publica (443/80).
ufw default deny incoming && ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable

# Logs de Docker con rotación
cat > /etc/docker/daemon.json <<'J'
{ "log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "5" }, "live-restore": true }
J
systemctl restart docker

echo "Siguiente: como deploy -> docker login ghcr.io (token SOLO read:packages),"
echo "copiar infra/vps/bin/* a /opt/plataforma/bin, crear /opt/plataforma/plataforma.env y generar secretos."
