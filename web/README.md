# SonicPulse (AcousticStream Web) — Music Streaming Platform

Modern, responsive music streaming frontend + modular API backend built with **Next.js App Router, React, TypeScript, Tailwind CSS, Lucide Icons**, and **Node SQLite** (with an included production **PostgreSQL / Supabase migration** at `../database/migrations/001_music_streaming_schema.sql`), integrated cleanly with the existing **AcousticAI Lab** Python/Flask studio backend (`:5000`).

---

## 1. Architecture & Stack

- **Frontend:** Next.js 15 App Router (`src/app/*`), React 19, TypeScript, Tailwind CSS v4, Lucide icons, persistent `<AudioProvider>` (`HtmlAudioProvider`) across routes, Light/Dark theme (`ThemeContext`), MediaSession + Keyboard shortcuts (`Space`, `Shift+Left/Right`, `M`).
- **Backend & Auth:** Next.js Route Handlers (`src/app/api/*`) with salted `scrypt` password hashing + HMAC-SHA256 `HttpOnly` session cookies, input validation, and rate limiting.
- **Database:** 13 relational tables (`users`, `artists`, `albums`, `tracks`, `genres`, `track_artists`, `audio_sources`, `playlists`, `playlist_tracks`, `user_library`, `favorites`, `listening_history`, `user_preferences`). Runs locally out of the box via Node 24 `node:sqlite`, or deploys cleanly to PostgreSQL/Supabase via `../database/migrations/001_music_streaming_schema.sql`.
- **Legal Audio Sources:** Only authorized full-track sources (local uploaded recordings in `/uploads/`, public-domain recordings, and server-authenticated **Loudly API** direct MP3s) plus official 30s preview or external link indicators—never scraping or bypassing DRM.

## 2. Quick Setup

```bash
cd web
cp .env.example .env
npm install
npm run dev
```

Open `http://127.0.0.1:3000` (start the Python AcousticAI backend on `:5000` alongside if you want `/uploads/...` local audio streaming and CNN/Loudly AI tools).

## 3. Testing & Production Build

```bash
npm run typecheck
npm test
npm run build
npm run start
```
