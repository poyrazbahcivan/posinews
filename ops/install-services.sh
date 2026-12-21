#!/usr/bin/env bash
set -euo pipefail

# Promote PosiNews v2 (posi.poyraz.us -> 127.0.0.1:8765) to hardened system systemd units.
SRC=/home/pyro/Projects/posinews/v2/ops

# Stop user-level units first so port 8765 is free
systemctl --user disable --now posinews-web.service posinews-pipeline.timer 2>/dev/null || true

install -m 0644 "$SRC/posinews-web.service" /etc/systemd/system/posinews-web.service
install -m 0644 "$SRC/posinews-pipeline.service" /etc/systemd/system/posinews-pipeline.service
install -m 0644 "$SRC/posinews-pipeline.timer" /etc/systemd/system/posinews-pipeline.timer
mkdir -p /etc/systemd/system/posinews-web.service.d
install -m 0644 "$SRC/30-kalman-sandbox.conf" /etc/systemd/system/posinews-web.service.d/30-kalman-sandbox.conf

systemctl daemon-reload
systemctl enable --now posinews-web.service posinews-pipeline.timer
sleep 2
curl -sf -H "Host: posi.poyraz.us" http://127.0.0.1:8765/healthz && echo ""
echo "System units installed and verified on 127.0.0.1:8765."
