import { DatabaseSync } from "node:sqlite";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

const DEFAULT_DB_PATH = path.resolve(process.cwd(), "data", "streaming.db");
const LEGACY_BACKEND_DB = path.resolve(process.cwd(), "..", "database", "music_intelligence.db");

let dbInstance: DatabaseSync | null = null;

function hashPasswordSeed(password: string): string {
  const salt = crypto.randomBytes(16).toString("hex");
  const hash = crypto.scryptSync(password, salt, 64).toString("hex");
  return `${salt}:${hash}`;
}

export function slugify(text: string): string {
  return String(text || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/(^-|-$)/g, "") || "item";
}

function initSchema(db: DatabaseSync) {
  db.exec(`
    PRAGMA foreign_keys = ON;
    PRAGMA journal_mode = WAL;

    CREATE TABLE IF NOT EXISTS users (
      id TEXT PRIMARY KEY,
      email TEXT NOT NULL UNIQUE,
      username TEXT NOT NULL UNIQUE,
      display_name TEXT NOT NULL,
      password_hash TEXT NOT NULL,
      avatar_url TEXT NOT NULL DEFAULT '',
      role TEXT NOT NULL DEFAULT 'listener',
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS genres (
      id TEXT PRIMARY KEY,
      name TEXT NOT NULL UNIQUE,
      slug TEXT NOT NULL UNIQUE,
      description TEXT NOT NULL DEFAULT '',
      accent_hex TEXT NOT NULL DEFAULT '#fa2d48',
      created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS artists (
      id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      slug TEXT NOT NULL UNIQUE,
      bio TEXT NOT NULL DEFAULT '',
      country TEXT NOT NULL DEFAULT 'Global',
      image_url TEXT NOT NULL DEFAULT '',
      monthly_plays INTEGER NOT NULL DEFAULT 0,
      verified INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS albums (
      id TEXT PRIMARY KEY,
      title TEXT NOT NULL,
      primary_artist_id TEXT NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
      genre_id TEXT REFERENCES genres(id) ON DELETE SET NULL,
      release_date TEXT DEFAULT '',
      artwork_url TEXT NOT NULL DEFAULT '',
      album_type TEXT NOT NULL DEFAULT 'album',
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS tracks (
      id TEXT PRIMARY KEY,
      title TEXT NOT NULL,
      album_id TEXT NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
      genre_id TEXT REFERENCES genres(id) ON DELETE SET NULL,
      duration_seconds INTEGER NOT NULL DEFAULT 30,
      track_number INTEGER NOT NULL DEFAULT 1,
      release_date TEXT DEFAULT '',
      artwork_url TEXT NOT NULL DEFAULT '',
      lyrics_text TEXT NOT NULL DEFAULT '',
      bpm REAL,
      explicit_content INTEGER NOT NULL DEFAULT 0,
      availability_status TEXT NOT NULL DEFAULT 'streamable',
      license_type TEXT NOT NULL DEFAULT 'user_owned',
      play_count INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS track_artists (
      track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
      artist_id TEXT NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
      role TEXT NOT NULL DEFAULT 'primary',
      position INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY (track_id, artist_id, role)
    );

    CREATE TABLE IF NOT EXISTS audio_sources (
      id TEXT PRIMARY KEY,
      track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
      provider_type TEXT NOT NULL,
      stream_url TEXT NOT NULL,
      external_url TEXT NOT NULL DEFAULT '',
      mime_type TEXT NOT NULL DEFAULT 'audio/mpeg',
      bitrate_kbps INTEGER NOT NULL DEFAULT 320,
      is_full_track INTEGER NOT NULL DEFAULT 1,
      is_primary INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      UNIQUE (track_id, provider_type, stream_url)
    );

    CREATE TABLE IF NOT EXISTS playlists (
      id TEXT PRIMARY KEY,
      owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      title TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      artwork_url TEXT NOT NULL DEFAULT '',
      is_public INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS playlist_tracks (
      id TEXT PRIMARY KEY,
      playlist_id TEXT NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
      track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
      position INTEGER NOT NULL DEFAULT 0,
      added_by TEXT REFERENCES users(id) ON DELETE SET NULL,
      added_at TEXT NOT NULL DEFAULT (datetime('now')),
      UNIQUE (playlist_id, track_id)
    );

    CREATE TABLE IF NOT EXISTS user_library (
      id TEXT PRIMARY KEY,
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      entity_type TEXT NOT NULL,
      entity_id TEXT NOT NULL,
      saved_at TEXT NOT NULL DEFAULT (datetime('now')),
      UNIQUE (user_id, entity_type, entity_id)
    );

    CREATE TABLE IF NOT EXISTS favorites (
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      PRIMARY KEY (user_id, track_id)
    );

    CREATE TABLE IF NOT EXISTS listening_history (
      id TEXT PRIMARY KEY,
      user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
      track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
      played_at TEXT NOT NULL DEFAULT (datetime('now')),
      progress_seconds INTEGER NOT NULL DEFAULT 0,
      completed INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS user_preferences (
      user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
      theme TEXT NOT NULL DEFAULT 'dark',
      audio_quality TEXT NOT NULL DEFAULT 'high',
      autoplay_next INTEGER NOT NULL DEFAULT 1,
      crossfade_seconds INTEGER NOT NULL DEFAULT 0,
      reduced_motion INTEGER NOT NULL DEFAULT 0,
      updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE INDEX IF NOT EXISTS idx_tracks_album ON tracks (album_id, track_number);
    CREATE INDEX IF NOT EXISTS idx_tracks_genre ON tracks (genre_id);
    CREATE INDEX IF NOT EXISTS idx_tracks_title ON tracks (title);
    CREATE INDEX IF NOT EXISTS idx_playlist_tracks_order ON playlist_tracks (playlist_id, position);
    CREATE INDEX IF NOT EXISTS idx_history_user_time ON listening_history (user_id, played_at DESC);
  `);
}

function seedAuthorizedCatalog(db: DatabaseSync) {
  const existingTracks = db.prepare("SELECT COUNT(*) AS cnt FROM tracks").get() as { cnt: number };
  if (existingTracks.cnt > 0) return;

  const curatorId = "usr_curator_01";
  const demoUserId = "usr_demo_listener";
  db.prepare(`
    INSERT OR IGNORE INTO users (id, email, username, display_name, password_hash, role)
    VALUES (?, ?, ?, ?, ?, ?)
  `).run(curatorId, "curator@sonicpulse.local", "curator", "SonicPulse Editorial", hashPasswordSeed("CuratorPass!2026"), "admin");

  db.prepare(`
    INSERT OR IGNORE INTO users (id, email, username, display_name, password_hash, role)
    VALUES (?, ?, ?, ?, ?, ?)
  `).run(demoUserId, "demo@sonicpulse.local", "listener", "Alex Rivera", hashPasswordSeed("DemoPass!2026"), "listener");

  db.prepare(`
    INSERT OR IGNORE INTO user_preferences (user_id, theme, audio_quality, autoplay_next, crossfade_seconds, reduced_motion)
    VALUES (?, 'dark', 'high', 1, 2, 0)
  `).run(demoUserId);

  const genreDefs = [
    ["gen_classical", "Classical", "classical", "Orchestral symphonies, strings, and acoustic chamber works.", "#d4a359"],
    ["gen_acoustic", "Acoustic & World", "acoustic-world", "Warm instrumental arrangements, regional melodies, and organic timbres.", "#10b981"],
    ["gen_pop", "Pop & Contemporary", "pop", "Modern vocal grooves, bright rhythm hooks, and crisp studio mixes.", "#fa2d48"],
    ["gen_hiphop", "Hip-Hop & Beats", "hiphop", "Syncopated percussion, sub-bass grooves, and rhythmic production.", "#6366f1"],
    ["gen_ambient", "Ambient & Focus", "ambient-focus", "Atmospheric textures designed for deep study and relaxation.", "#06b6d4"],
    ["gen_electronic", "Electronic & Synth", "electronic", "Synthesizer soundscapes, pulsing arpeggios, and club textures.", "#a855f7"],
  ];

  const insGenre = db.prepare("INSERT OR IGNORE INTO genres (id, name, slug, description, accent_hex) VALUES (?, ?, ?, ?, ?)");
  for (const g of genreDefs) {
    insGenre.run(...g);
  }

  const insArtist = db.prepare(
    "INSERT OR IGNORE INTO artists (id, name, slug, bio, country, image_url, monthly_plays, verified) VALUES (?, ?, ?, ?, ?, ?, ?, 1)"
  );
  const insAlbum = db.prepare(
    "INSERT OR IGNORE INTO albums (id, title, primary_artist_id, genre_id, release_date, artwork_url, album_type) VALUES (?, ?, ?, ?, ?, ?, ?)"
  );
  const insTrack = db.prepare(
    `INSERT OR IGNORE INTO tracks
      (id, title, album_id, genre_id, duration_seconds, track_number, release_date, artwork_url, lyrics_text, bpm, explicit_content, availability_status, license_type, play_count)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 'streamable', ?, ?)`
  );
  const insTA = db.prepare("INSERT OR IGNORE INTO track_artists (track_id, artist_id, role, position) VALUES (?, ?, ?, ?)");
  const insSrc = db.prepare(
    "INSERT OR IGNORE INTO audio_sources (id, track_id, provider_type, stream_url, external_url, mime_type, bitrate_kbps, is_full_track, is_primary) VALUES (?, ?, ?, ?, ?, ?, 320, 1, 1)"
  );

  const syncedItems: Array<{
    id: string;
    title: string;
    artist: string;
    album: string;
    genre: string;
    duration: number;
    bpm: number;
    fileUrl: string;
    artworkUrl: string;
    licenseType: string;
    lyrics: string;
  }> = [];

  if (fs.existsSync(LEGACY_BACKEND_DB)) {
    try {
      const legacy = new DatabaseSync(LEGACY_BACKEND_DB, { open: true, readOnly: true });
      const rows = legacy.prepare(`
        SELECT id, song_title, artist, album, genre, duration, bpm, file_url, extra_json
        FROM analyses
        WHERE file_url IS NOT NULL AND file_url != ''
        ORDER BY rowid DESC
        LIMIT 40
      `).all() as Array<{
        id: string;
        song_title: string | null;
        artist: string | null;
        album: string | null;
        genre: string | null;
        duration: number | null;
        bpm: number | null;
        file_url: string;
        extra_json: string | null;
      }>;
      const seenUrl = new Set<string>();
      for (const r of rows) {
        const title = (r.song_title || "").trim();
        if (!title || title.length < 3) continue;
        if (seenUrl.has(title.toLowerCase())) continue;
        const diskPath = path.resolve(process.cwd(), "..", r.file_url.replace(/^\/+/, ""));
        if (!fs.existsSync(diskPath)) continue;
        seenUrl.add(title.toLowerCase());
        let artworkUrl = "";
        try {
          const ex = JSON.parse(r.extra_json || "{}");
          artworkUrl = String(ex.artwork_url || "");
        } catch {
          artworkUrl = "";
        }
        const artName = (r.artist || "").trim() || "Studio Archive Artist";
        const isPublicDomain = /kevin macleod|gtzan|soft steps|whispered/i.test(`${title} ${artName}`);
        syncedItems.push({
          id: `trk_${String(r.id).replace(/[^a-zA-Z0-9]/g, "").slice(0, 14)}`,
          title,
          artist: artName === "Featured Artist" ? "AcousticAI Studio Archive" : artName,
          album: (r.album || "Studio Vault Collection").trim(),
          genre: (r.genre || "Acoustic & World").trim(),
          duration: Math.max(15, Math.round(Number(r.duration || 120))),
          bpm: Number(r.bpm || 110),
          fileUrl: r.file_url,
          artworkUrl,
          licenseType: isPublicDomain ? "public_domain" : "user_owned",
          lyrics: `[Instrumental & Studio Reference Track]\n${title}\nPerformed by ${artName}\nTempo: ${Math.round(Number(r.bpm || 110))} BPM`,
        });
        if (syncedItems.length >= 10) break;
      }
      legacy.close();
    } catch {
      // ignore
    }
  }

  const genreMap: Record<string, string> = {
    classical: "gen_classical",
    pop: "gen_pop",
    hiphop: "gen_hiphop",
    "hip-hop": "gen_hiphop",
    reggae: "gen_acoustic",
    ambient: "gen_ambient",
    electronic: "gen_electronic",
  };

  for (let i = 0; i < syncedItems.length; i++) {
    const it = syncedItems[i];
    const artSlug = slugify(it.artist);
    const artistId = `art_${artSlug.slice(0, 22)}`;
    const albumId = `alb_${slugify(it.album).slice(0, 22)}`;
    const gKey = it.genre.toLowerCase();
    const genreId =
      Object.entries(genreMap).find(([k]) => gKey.includes(k))?.[1] || "gen_acoustic";

    insArtist.run(artistId, it.artist, artSlug, `${it.artist} is an authorized artist featured in SonicPulse.`, "Global", it.artworkUrl, 42000 + i * 7500);
    insAlbum.run(albumId, it.album, artistId, genreId, "2025-01-15", it.artworkUrl, "album");
    insTrack.run(it.id, it.title, albumId, genreId, it.duration, i + 1, "2025-01-15", it.artworkUrl, it.lyrics, it.bpm, it.licenseType, 1200 + i * 310);
    insTA.run(it.id, artistId, "primary", 0);
    const mime = it.fileUrl.toLowerCase().endsWith(".wav") ? "audio/wav" : "audio/mpeg";
    insSrc.run(`src_${it.id}`, it.id, "local_upload", it.fileUrl, "", mime);
  }

  db.prepare(
    "INSERT OR IGNORE INTO playlists (id, owner_id, title, description, artwork_url, is_public) VALUES (?, ?, ?, ?, '', 1)"
  ).run("pl_studio_focus", curatorId, "Acoustic & Studio Focus", "Authorized orchestral, ambient, and instrumental tracks ready for uninterrupted playback.");
  db.prepare(
    "INSERT OR IGNORE INTO playlists (id, owner_id, title, description, artwork_url, is_public) VALUES (?, ?, ?, ?, '', 1)"
  ).run("pl_authorized_vault", demoUserId, "My Authorized Vault", "Saved studio uploads, open-license recordings, and Loudly AI tracks.");

  const insPt = db.prepare("INSERT OR IGNORE INTO playlist_tracks (id, playlist_id, track_id, position, added_by) VALUES (?, ?, ?, ?, ?)");
  syncedItems.forEach((it, idx) => {
    insPt.run(`pt_1_${idx}`, "pl_studio_focus", it.id, idx, curatorId);
    if (idx < 4) insPt.run(`pt_2_${idx}`, "pl_authorized_vault", it.id, idx, demoUserId);
  });
}

export function getDb(customPath?: string): DatabaseSync {
  const target = customPath || process.env.STREAMING_DB_PATH || DEFAULT_DB_PATH;
  if (!dbInstance || customPath) {
    fs.mkdirSync(path.dirname(target), { recursive: true });
    const conn = new DatabaseSync(target);
    initSchema(conn);
    seedAuthorizedCatalog(conn);
    if (customPath) return conn;
    dbInstance = conn;
  }
  return dbInstance;
}
