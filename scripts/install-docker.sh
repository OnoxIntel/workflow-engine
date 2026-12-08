#!/usr/bin/env bash
set -euo pipefail

# Install Docker Engine + Compose plugin (Ubuntu/Debian).
# Run with sudo: sudo ./scripts/install-docker.sh

if command -v docker >/dev/null 2>&1; then
  echo "Docker is already installed:"
  docker --version
  docker compose version || true
  exit 0
fi

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "Please run as root (use sudo): sudo ./scripts/install-docker.sh"
  exit 1
fi

apt-get update
apt-get install -y ca-certificates curl gnupg

install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc

. /etc/os-release
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/${ID} \
  ${VERSION_CODENAME} stable" > /etc/apt/sources.list.d/docker.list

apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

systemctl enable docker
systemctl start docker

echo "Docker installed. Verify with: docker --version && docker compose version"
echo "If you want to run docker without sudo: sudo usermod -aG docker $SUDO_USER"
