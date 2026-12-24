# Android client

The web console in `/web` is a Progressive Web App shell and can be installed from a supported Android browser after it is served over HTTPS. The PWA shell caches static assets only; authenticated API data is not cached offline.

A signed Android APK is not produced by this repository yet. Native Android packaging, device testing, secure token storage using Android Keystore, deep links, push notifications and Play Store signing remain pending. Do not treat the PWA as a native APK.
