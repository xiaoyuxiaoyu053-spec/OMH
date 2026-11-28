# MyPlatform MVP integration plan

This branch adds the first working slice of a self-hosted publishing platform.

## Added in this change

- `platform-server/`: standard-library Python API, SQLite metadata, file storage, Docker Compose deployment, and a smoke test.
- `crates/rustudio-platform/`: Rust HTTP client for registration/login, game creation/listing, `.rbxl`/`.rbxlx` upload, publish, and download.
- Workspace registration for `rustudio-platform`.

## Current boundary (important)

The new server and Rust client are implemented as a foundation. The existing Studio UI does **not yet** expose these operations, and the existing `rustudio-player` crate has **not yet** been converted into a separately packaged Android Player APK. The existing Android manifest is the Studio app manifest. This change does not claim that two APKs are already produced.

The Player needs a dedicated Android NativeActivity entry point that calls the player app, rather than the Studio `rustudio::android::run` entry point. It also needs a catalogue/login UI and a safe place-file download/open path. Those are the next integration tasks.

## Local server test

```bash
cd platform-server
python3 server.py
# in another terminal
./tests/smoke.sh
```

The smoke test registers an account, creates a game, uploads a tiny test `.rbxl` payload, publishes it, lists it, downloads it, and verifies byte-for-byte equality. The test payload is only a transport fixture, not a valid Roblox place file.

## Deploy to a cloud VPS

Install Docker + Compose on a Linux VPS, copy this repository, then:

```bash
cd platform-server
docker compose up -d --build
```

For public access, configure a domain and HTTPS reverse proxy first. Do not expose the plain HTTP port directly to the Internet. Use the HTTPS URL in Android clients. Persistent data is in the `platform-data` Docker volume; back it up.

## Client usage (Rust)

```rust
let mut client = rustudio_platform::PlatformClient::new("https://api.example.com")?;
let user = client.login("creator", "your-password")?;
let game = client.create_game("My first game", "Created on Android")?;
client.upload_place(&game.id, std::path::Path::new("/path/to/place.rbxl"))?;
client.publish(&game.id)?;
let games = client.list_games()?;
client.download_place(&games[0].id, std::path::Path::new("/tmp/game.rbxl"))?;
```

Do not hard-code user passwords or tokens. Persist tokens using Android Keystore-backed secure storage before adding a production login UI.

## API summary

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | health check |
| POST | `/api/register` | create account |
| POST | `/api/login` | login and issue bearer token |
| GET | `/api/me` | current user |
| POST | `/api/games` | create game record |
| GET | `/api/games` | published catalogue |
| PUT | `/api/games/{id}/file?filename=place.rbxl` | upload place bytes |
| POST | `/api/games/{id}/publish` | publish uploaded place |
| GET | `/api/games/{id}` | game metadata |
| GET | `/api/games/{id}/download` | download place bytes |
| DELETE | `/api/games/{id}` | delete own game |

The MVP stores and distributes place files; it does not host or execute user game sessions on the server. Multiplayer server simulation is out of scope for this first slice.


## Android Player shell (baseplate boot)

The Android NativeActivity target in `crates/rustudio-android` is currently
configured as the MyPlatform Player app. It starts directly in a built-in
baseplate place and begins a local Play session automatically. The former
Studio manifest is preserved as `manifest-studio.yaml` for the later separate
Studio APK target. The baseplate is a local sample place; it is not yet fetched
from the platform server.
