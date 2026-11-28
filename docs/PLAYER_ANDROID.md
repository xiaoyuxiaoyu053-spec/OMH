# MyPlatform Player for Android

This Android target is currently built as the Player client, not the Studio
editor. On launch it creates a small built-in place containing a 512×512
anchored Baseplate and a neutral SpawnLocation, then automatically starts a
local Play session. The app has no game catalogue or account screen yet.

## Build

Requirements are the Android toolchain documented in [ANDROID.md](ANDROID.md),
including Rust, Android NDK/SDK and `x` (xbuild). From the repository root:

```sh
x build -p rustudio-android --platform android --arch arm64 --format apk --release
```

The resulting APK is the Android Player package (`dev.rustudio.player`,
labelled `MyPlatform Player`). The previous Studio manifest is preserved at
`crates/rustudio-android/manifest-studio.yaml`; it is not currently wired as
a second APK target.

## Current scope

- Starts directly in the built-in baseplate place.
- Starts Play automatically after the first viewport frames.
- Uses the existing Rustudio game runtime, renderer, physics and Luau engine.
- Uses local/offline game data; it does not yet log in to MyPlatform's API or
  download published games.
- Does not host multiplayer sessions.

The baseplate is a starter place, not a server-hosted experience. The next
step is to connect this client to the MyPlatform catalogue/download API and
load the selected place into the same runtime.
