# MyPlatform self-hosted API (MVP)

A small private publishing backend for the Rustudio-based Android Studio/Player project.
It uses only Python's standard library and SQLite; no pip dependencies.

## Run locally

```bash
python3 server.py
```

Health check: `http://127.0.0.1:8080/health`.

## Run with Docker

```bash
docker compose up -d --build
```

Persistent SQLite database and uploaded place files live in the `platform-data` volume.

## API

All endpoints except `/health`, `/api/register`, and `/api/login` require `Authorization: Bearer <token>`.

- `POST /api/register` JSON `{ "username": "creator", "password": "at-least-8-chars" }`
- `POST /api/login` JSON with the same fields
- `GET /api/me`
- `POST /api/games` JSON `{ "name": "My first game", "description": "..." }`
- `PUT /api/games/{id}/file?filename=place.rbxl` raw `.rbxl` or `.rbxlx` bytes
- `POST /api/games/{id}/publish`
- `GET /api/games` published game catalogue
- `GET /api/games/{id}` game metadata
- `GET /api/games/{id}/download` raw place bytes
- `DELETE /api/games/{id}` delete own game

Upload cap defaults to 256 MiB (`MAX_UPLOAD_BYTES`). Passwords are PBKDF2-HMAC-SHA256 hashed; bearer tokens are stored as SHA-256 hashes. Game IDs are random opaque IDs. File names are sanitized and files are stored under the server's data directory.

## Deployment security notes

This is an MVP, not a hardened public production service. **Do not expose port 8080 directly to the public Internet.** Put it behind a TLS reverse proxy (Caddy/Nginx/Traefik), use HTTPS from Android, configure backups, firewall the origin, and add rate limiting / email verification / account recovery before opening registration publicly. There is no multiplayer session server in this MVP. The API stores and serves place files; it does not execute untrusted uploaded games server-side.
