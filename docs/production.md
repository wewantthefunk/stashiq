# Production

This describes one way to host StashIQ yourself: Docker on a single machine, with a Cloudflare Tunnel (`cloudflared`) on the same machine sending traffic to the frontend. The examples use the machine address `192.0.2.10` and the public URL `https://stashiq.example.com`.

## Set up

1. Copy `.env.example` to `.env` and edit it. Set `JWT_SECRET`, `POSTGRES_PASSWORD`, `PUBLIC_URL`, `FRONTEND_BASE_URL`, `CORS_ALLOW_ALL=false`, `CORS_ORIGINS` and `SMTP_*`. See the production block in `.env.example`, which also keeps the API and database ports on localhost.

2. Start with the **prod** overlay (no source bind mounts, no uvicorn reload):

   ```bash
   ./scripts/compose-prod.sh up --build -d
   ```

3. Point the tunnel at the app. It only needs port **3000**:

   ```yaml
   ingress:
     - hostname: stashiq.example.com
       service: http://127.0.0.1:3000
     - service: http_status:404
   ```

4. Create the first admin, with the backend reachable on localhost only:

   ```bash
   curl -X POST "http://127.0.0.1:8001/api/auth/register" \
     -H "Content-Type: application/json" \
     -d '{"username":"you@example.com","password":"STRONG","role":"admin"}'
   ```

   This only works while there are no users. After that, add people under **Admin → Users**.

Do **not** use `./scripts/compose-up.sh` on the production host. It overwrites the URLs in `.env` for local network use.

## Update

```bash
git pull && ./scripts/compose-prod.sh up --build -d
```

## Email

New users are invited by email. Set `SMTP_*` in `.env` to send invites automatically; otherwise the admin screen shows a link to copy. See [Users and passwords](api.md#users-and-passwords).

## QR codes and labels

Set `PUBLIC_URL` in `.env` to the address the bin QR codes should open (for example `https://stashiq-test.example.com`). It overrides `FRONTEND_BASE_URL` for those links. `FRONTEND_BASE_URL` stays for local network access.

Print labels from **Admin → Bins → Label**, or open `/bins/{id}/label`.

Labels print two per page. Use **Chrome or Brave**: Firefox often puts one label on each page after the first sheet, and the app shows a warning there. If you use Firefox, open the same print URL in Chrome, save it as a PDF, then print the PDF.
