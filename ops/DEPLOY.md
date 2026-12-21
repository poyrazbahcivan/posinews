# PosiNews v2 Deployment Kit (NOT INSTALLED)

These systemd units follow the nucleus security baseline:
- Loopback-only bind (`127.0.0.1:8765`), fronted by a reverse proxy or Cloudflare tunnel only if approved.
- No API keys or secrets required at runtime (RSS-only ingest, local ONNX inference).
- Sandboxed with `NoNewPrivileges`, `PrivateTmp`, `ProtectSystem=strict`, `ProtectHome=read-only`, and scoped `ReadWritePaths`.

## Status
Files in `ops/` are ready for review and are NOT installed or enabled.
Deployment, domain renewal (`posinews.us` expired), and public traffic require Poyraz's explicit approval.

## Manual installation (when approved)
```bash
sudo cp ops/posinews-api.service ops/posinews-pipeline.service ops/posinews-pipeline.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now posinews-api.service posinews-pipeline.timer
```

## Commercial-use note before public launch
See `docs/MODEL_CARD.md`: BABE and Baly/AllSides are research datasets. Retrain `lean` and `loaded` on commercially licensed or self-annotated labels before charging money or selling API access.
