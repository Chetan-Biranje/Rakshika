# Mobile & Desktop App Packaging Guide

Rakshika ships today as a **production-ready Installable Progressive Web App (PWA)** — working on **Android, iOS, Windows, macOS, and Linux** directly from the browser with zero store fees or signing overhead.

## 1. Install Now (PWA — Recommended)
- Open **`https://rakshika.chetanbiranje.dev/`** (or your self-hosted URL).
- On **Chrome / Edge (Android & Desktop)**: click **`More` → `Install Rakshika App`** (or browser menu → **Install app**).
- On **Safari (iOS)**: tap **Share → Add to Home Screen**.

Included PWA assets: `web/manifest.webmanifest`, `web/icon.svg`, `web/icon-192.png`, `web/icon-512.png`, `web/sw.js`.

## 2. Optional Native Android App (Capacitor)
To produce a signed `.apk` / `.aab` for Play Store distribution (requires **Node 20+**, **Java 17**, **Android Studio / SDK**, and your own signing keystore):

```bash
npm init -y
npm install @capacitor/core @capacitor/cli @capacitor/android
npx cap init Rakshika dev.chetanbiranje.rakshika --web-dir web
npx cap add android
npx cap sync android
npx cap open android
```

Set `server.url` in `capacitor.config.json` to your HTTPS deployment URL (e.g., `https://rakshika.chetanbiranje.dev`) if bundling as a thin online shell, and build/sign the release bundle in Android Studio.

## 3. Optional Desktop App (Tauri)
To produce a lightweight Windows `.msi/.exe`, macOS `.dmg`, or Linux `.AppImage` (requires **Rust** and **Tauri CLI**):

```bash
npm install --save-dev @tauri-apps/cli
npx tauri init
# Point frontendDist to ../web and devUrl to http://127.0.0.1:3000
npx tauri build
```

> **Note:** Never commit signing keystores, `.jks` files, or release credentials to this repository.
