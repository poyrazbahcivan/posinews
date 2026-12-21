# PosiNews v2 Deployment Kit (`posi.poyraz.us`)

Loopback origin: `127.0.0.1:8765` (Cloudflare Tunnel routes `posi.poyraz.us -> http://127.0.0.1:8765`).

## Current state
- Running live via user systemd (`posinews-web.service`, `posinews-pipeline.timer`, `Linger=yes`) on `127.0.0.1:8765`.
- Hardened root system units and sandbox drop-in (`30-kalman-sandbox.conf`) are ready in this folder.

## Remaining owner steps
1. **Cloudflare Zero Trust:** Add Public Hostname `posi.poyraz.us` pointing to `http://127.0.0.1:8765` on the existing nucleus tunnel.
2. **Promote to root-hardened sandbox (recommended):**
   ```bash
   sudo bash /home/pyro/Projects/posinews/v2/ops/install-services.sh
   ```

## Commercial-use note
BABE and Baly/AllSides are research datasets. Retrain `lean` and `loaded` on commercially licensed or self-annotated labels before charging money or selling API access.
