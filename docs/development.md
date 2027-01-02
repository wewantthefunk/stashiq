# Development

## Ports

Default ports on the host, which you can change in `.env`:

| Service | Address | Setting |
|---------|---------|---------|
| App | <http://localhost:3000> | `FRONTEND_HOST_PORT` |
| API | <http://localhost:8001> (container port 8000) | `BACKEND_HOST_PORT` |
| PostgreSQL | `localhost:5433` | `DB_HOST_PORT` |

The API and database use 8001 and 5433 so they can run beside other projects. If you see `port is already allocated`, change the setting for that port in `.env`, then run:

```bash
docker compose down
docker compose up --build
```

## Hot reload in Docker

```bash
./scripts/compose-dev.sh up
```

## Frontend only

```bash
cd frontend
cp .env.example .env   # optional
npm install
npm run dev
```

Vite passes `/api` to the backend, so you usually do **not** need `VITE_API_URL`.

## Format

Backend Python is formatted with [Black](https://black.readthedocs.io/). From `backend/`:

```bash
pip install -r requirements.txt
black .
black --check .
```

## Tests

Backend, with Python 3.11. The tests use an in-memory SQLite database:

```bash
cd backend
pip install -r requirements.txt
pytest
```

Or in the backend container:

```bash
docker compose run --rm backend pytest
```

Frontend:

```bash
cd frontend
npm ci
npm test
npm run lint
npm run build
```
