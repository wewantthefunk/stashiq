# API

The running backend serves interactive docs at `http://localhost:8001/docs` and a health check at `GET /health`.

## Endpoints

| Area | Endpoints |
|------|-----------|
| Auth | `POST /api/auth/login`, `GET /api/auth/invite`, `POST /api/auth/invite/accept`, `POST /api/auth/change-password`, `POST /api/auth/forgot-password`, `GET /api/auth/me` |
| API keys | `GET/POST /api/api-keys`, `DELETE /api/api-keys/{id}`, `GET /api/api-keys/me` (admin manages keys; agents use `Authorization: Bearer stiq_…`) |
| Users | `GET/POST /api/users`, `POST /api/users/{id}/resend-invite`, `PATCH/DELETE /api/users/{id}` (admin) |
| Locations | `GET/POST /api/locations`, `DELETE /api/locations/{id}` |
| Bins | `GET/POST /api/bins`, `PATCH/DELETE /api/bins/{id}`, `GET /api/bins/{id}`, `GET /api/bins/{id}/qr` (`?location_id=` on list; delete requires empty bin) |
| Items | `GET/POST /api/items`, `PATCH /api/items/{id}` (admin), `GET /api/search/items` |
| Actions | `GET/POST /api/actions`, `DELETE /api/actions/{id}` |
| Inventory | `POST /api/bins/{id}/adjust` (requires `action_id`) |
| Logs | `GET /api/logs?bin_id=&user_id=` |
| Reports | `GET /api/reports/user-activity?user_id=&from=&to=` |
| Coaches | `POST /api/coaches`, `POST /api/coaches/{id}/issue`, `/return`, `/remove` |
| Kits | `GET/POST /api/kits`, `PUT/DELETE /api/kits/{id}` |
| Stock | `GET /api/stock`, `PUT/DELETE /api/stock/{item_id}/thresholds`, `POST/DELETE /api/stock/{item_id}/order`, `POST /api/stock/{item_id}/order/receive` |

## Coach bins and stock levels

A coach bin is a bin with `is_coach` set. Issuing and returning move stock between a storage bin and a coach in one transaction. The storage side is logged with the existing check-out/check-in action (created if missing); the coach side is logged as `COACH_GEAR`. Issuing without `from_bin_id` records gear that was checked out earlier. Kits are saved groups of items and quantities; issuing one sends its lines to the issue endpoint with `kit_id`.

Available stock is the total across storage bins only. An item with a minimum is **out** at 0, **low** at or below the minimum, and **on order** while an order is open. Admins and operators can both manage coaches, thresholds and orders.

## Users and passwords

New users are invited by **email** (no password on create). They open `/welcome?token=…` from the invite link, set a password, and sign in. Configure `SMTP_*` in `.env` to send invites automatically; otherwise the admin UI shows a copyable link.

Signed-in users can change password under **Account**. **Forgot password** always responds with a generic message (never returns a reset link). If the account exists and SMTP is configured, it emails a link to choose a new password. The current password keeps working until then. An admin can also use **Admin → Users → Reset password**, which emails the link, or shows it to copy if the email can't be sent.

All routes except login, forgot-password, invite verify/accept, and health require `Authorization: Bearer <token>`.

## API keys (agents & automation)

Admins create keys under **Admin → API keys**. The full key (`stiq_…`) is shown **once**; only a short prefix is stored in the UI afterward. Keys are hashed on the server with `JWT_SECRET`, or with `API_KEY_PEPPER` if you set it in `.env`. Setting or changing it stops existing keys working, so create new ones afterwards.

Use the same header as a login JWT:

```bash
curl -s -H "Authorization: Bearer stiq_YOUR_KEY_HERE" http://localhost:8001/api/bins
```

Key roles:

| Role | Can do |
|------|--------|
| **viewer** | Read only. Every add/edit/delete/adjust request is refused (403). Use for AI agents that only report. |
| **operator** | Read, search, and adjust bin quantities. |
| **admin** | Everything, including catalog, locations, users and keys. |

Give agents a **viewer** key unless they truly need to change stock. Revoke a key anytime; audit log entries show `API key · <label>` when a key adjusts inventory.

## Read-only MCP connector (Claude and other AI agents)

`POST /mcp` is a read-only [Model Context Protocol](https://modelcontextprotocol.io) server (Streamable HTTP, stateless JSON). It accepts **viewer keys only**; login tokens and admin/operator keys are refused. It is served through the frontend proxy, so the existing tunnel already exposes it at `https://<your-host>/mcp`.

Tools: `list_locations`, `list_bins`, `get_bin`, `list_items`, `search_items`, `inventory_totals`, `list_actions`, `inventory_history` (filter by item, bin, action, date range; up to 2,000 rows), `outstanding_checkouts` (checked out but not yet checked back in), `stock_status` (available stock against minimums; `needs_order_only` lists what to reorder), `list_coaches` (equipment held by each coach). `inventory_totals` excludes coach bins from `total_quantity`.

Authentication, either way:

- Header: `Authorization: Bearer stiq_…` on `https://<your-host>/mcp`
- Key in the URL, for clients that cannot send headers: `https://<your-host>/mcp/k/stiq_…` (treat this URL like a password; revoke the key if it leaks)

Add it to Claude: **Settings → Connectors → Add custom connector**, paste the URL. If your account offers **Request headers**, use `https://<your-host>/mcp` with `Authorization: Bearer` and the key; otherwise use the `/mcp/k/…` URL.

Quick check:

```bash
curl -s https://<your-host>/mcp -H "Authorization: Bearer stiq_YOUR_VIEWER_KEY" \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Registration

`POST /api/auth/register` only works on an empty install (to create the first admin). Once any user exists it returns 403; add people under **Admin → Users**.
