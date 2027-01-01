# StashIQ

StashIQ tracks equipment for a youth sports business: what it owns, which bin each item is in, and who has it.

- **Bins and locations.** Every item sits in a bin, and every bin has a location. Scan a bin's QR label with a phone to open it.
- **History.** Each quantity change is logged with the user, the action, and the amount before and after.
- **Coaches.** Issue equipment to a coach and take it back, one item at a time or as a saved kit.
- **Stock levels.** Set a minimum for an item to see what is low, out or on order.
- **Read-only access for AI agents.** An MCP endpoint answers inventory questions and cannot change anything.

## Who uses it

The business's staff use it in a phone or desktop browser. Operators look up items, adjust quantities, issue equipment to coaches and manage stock levels. Admins also manage bins, locations, items, users and API keys.

<!-- SCREENSHOT: save it as docs/images/stock.png, then replace the line below with:
![The Stock page, with items grouped by stock level](docs/images/stock.png)
Use made-up data only: no real names, email addresses or web addresses. -->
*Screenshot to be added: the Stock page.*

## Run it with Docker

You need Docker with Compose.

```bash
git clone https://github.com/wewantthefunk/stashiq.git
cd stashiq
docker compose up --build -d
```

Create the first admin. This only works while there are no users:

```bash
curl -X POST http://localhost:8001/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"admin@example.com","password":"changeme","role":"admin"}'
```

Open <http://localhost:3000> and sign in with that email and password. The API docs are at <http://localhost:8001/docs>.

These defaults are for trying it on your own computer. Before putting it online, follow the [production guide](docs/production.md).

## How it's built

- **Backend** (`backend/`): Python 3.11, FastAPI, SQLAlchemy, PostgreSQL 16
- **Frontend** (`frontend/`): React, TypeScript, Vite, Tailwind, with QR scanning in the browser
- **Tests**: pytest for the backend, Vitest for the frontend, both run by GitHub Actions

## More

- [Production](docs/production.md): hosting, email, QR codes and labels
- [Phone access](docs/phone-access.md): using it over Wi-Fi, and firewall troubleshooting
- [Development](docs/development.md): ports, hot reload and tests
- [API](docs/api.md): endpoints, API keys and the MCP connector

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) for the full text.
