-- ============================================================================
-- ACOUSTICSTREAM / SONICPULSE — RELATIONAL MUSIC STREAMING SCHEMA (POSTGRESQL / SUPABASE)
-- Migration: 001_music_streaming_schema.sql
-- Includes: users, artists, albums, tracks, genres, track_artists, playlists,
-- playlist_tracks, user_library, favorites, listening_history, user_preferences, audio_sources
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Users
CREATE TABLE IF NOT EXISTS users (
  id            TEXT PRIMARY KEY DEFAULT encode(gen_random_bytes(12), 'hex'),
  email         TEXT NOT NULL UNIQUE,
  username      TEXT NOT NULL UNIQUE,
  display_name  TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  avatar_url    TEXT NOT NULL DEFAULT '',
  role          TEXT NOT NULL DEFAULT 'listener' CHECK (role IN ('listener', 'creator', 'admin')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_users_email ON users (email);

-- 2. Genres
CREATE TABLE IF NOT EXISTS genres (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL UNIQUE,
  slug        TEXT NOT NULL UNIQUE,
  description TEXT NOT NULL DEFAULT '',
  accent_hex  TEXT NOT NULL DEFAULT '#fa2d48',
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Artists
CREATE TABLE IF NOT EXISTS artists (
  id             TEXT PRIMARY KEY,
  name           TEXT NOT NULL,
  slug           TEXT NOT NULL UNIQUE,
  bio            TEXT NOT NULL DEFAULT '',
  country        TEXT NOT NULL DEFAULT 'Global',
  image_url      TEXT NOT NULL DEFAULT '',
  monthly_plays  INTEGER NOT NULL DEFAULT 0,
  verified       BOOLEAN NOT NULL DEFAULT TRUE,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_artists_name ON artists (name);

-- 4. Albums
CREATE TABLE IF NOT EXISTS albums (
  id               TEXT PRIMARY KEY,
  title            TEXT NOT NULL,
  primary_artist_id TEXT NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
  genre_id         TEXT REFERENCES genres(id) ON DELETE SET NULL,
  release_date     DATE,
  artwork_url      TEXT NOT NULL DEFAULT '',
  album_type       TEXT NOT NULL DEFAULT 'album' CHECK (album_type IN ('album', 'single', 'ep', 'compilation')),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_albums_artist ON albums (primary_artist_id);

-- 5. Tracks
CREATE TABLE IF NOT EXISTS tracks (
  id                  TEXT PRIMARY KEY,
  title               TEXT NOT NULL,
  album_id            TEXT NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
  genre_id            TEXT REFERENCES genres(id) ON DELETE SET NULL,
  duration_seconds    INTEGER NOT NULL CHECK (duration_seconds >= 0),
  track_number        INTEGER NOT NULL DEFAULT 1,
  release_date        DATE,
  artwork_url         TEXT NOT NULL DEFAULT '',
  lyrics_text         TEXT NOT NULL DEFAULT '',
  bpm                 REAL,
  explicit_content    BOOLEAN NOT NULL DEFAULT FALSE,
  availability_status TEXT NOT NULL DEFAULT 'streamable' CHECK (availability_status IN ('streamable', 'preview_only', 'external_only', 'unavailable')),
  license_type        TEXT NOT NULL DEFAULT 'user_owned' CHECK (license_type IN ('public_domain', 'creative_commons', 'user_owned', 'loudly_licensed', 'official_preview', 'external_link')),
  play_count          INTEGER NOT NULL DEFAULT 0,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tracks_album ON tracks (album_id, track_number);
CREATE INDEX IF NOT EXISTS idx_tracks_genre ON tracks (genre_id);
CREATE INDEX IF NOT EXISTS idx_tracks_title ON tracks (title);

-- 6. Track <-> Artists (Supports multiple artists and contributors)
CREATE TABLE IF NOT EXISTS track_artists (
  track_id  TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
  artist_id TEXT NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
  role      TEXT NOT NULL DEFAULT 'primary' CHECK (role IN ('primary', 'featured', 'composer', 'producer')),
  position  INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (track_id, artist_id, role)
);
CREATE INDEX IF NOT EXISTS idx_track_artists_artist ON track_artists (artist_id);

-- 7. Authorized Audio Sources (Metadata separated from stream endpoints)
CREATE TABLE IF NOT EXISTS audio_sources (
  id            TEXT PRIMARY KEY,
  track_id      TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
  provider_type TEXT NOT NULL CHECK (provider_type IN ('local_upload', 'cdn_mp3', 'hls', 'loudly_api', 'itunes_preview', 'external_link')),
  stream_url    TEXT NOT NULL,
  external_url  TEXT NOT NULL DEFAULT '',
  mime_type     TEXT NOT NULL DEFAULT 'audio/mpeg',
  bitrate_kbps  INTEGER NOT NULL DEFAULT 320,
  is_full_track BOOLEAN NOT NULL DEFAULT TRUE,
  is_primary    BOOLEAN NOT NULL DEFAULT FALSE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (track_id, provider_type, stream_url)
);
CREATE INDEX IF NOT EXISTS idx_audio_sources_track ON audio_sources (track_id, is_primary);

-- 8. Playlists
CREATE TABLE IF NOT EXISTS playlists (
  id           TEXT PRIMARY KEY,
  owner_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title        TEXT NOT NULL,
  description  TEXT NOT NULL DEFAULT '',
  artwork_url  TEXT NOT NULL DEFAULT '',
  is_public    BOOLEAN NOT NULL DEFAULT TRUE,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_playlists_owner ON playlists (owner_id);

-- 9. Playlist Tracks (Ordered track slots)
CREATE TABLE IF NOT EXISTS playlist_tracks (
  id          TEXT PRIMARY KEY,
  playlist_id TEXT NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
  track_id    TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
  position    INTEGER NOT NULL DEFAULT 0,
  added_by    TEXT REFERENCES users(id) ON DELETE SET NULL,
  added_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (playlist_id, track_id)
);
CREATE INDEX IF NOT EXISTS idx_playlist_tracks_order ON playlist_tracks (playlist_id, position);

-- 10. User Library (Saved Albums & Followed Artists)
CREATE TABLE IF NOT EXISTS user_library (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  entity_type TEXT NOT NULL CHECK (entity_type IN ('album', 'artist', 'playlist')),
  entity_id   TEXT NOT NULL,
  saved_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (user_id, entity_type, entity_id)
);
CREATE INDEX IF NOT EXISTS idx_user_library_user ON user_library (user_id, entity_type);

-- 11. Favorites (Liked Songs)
CREATE TABLE IF NOT EXISTS favorites (
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  track_id   TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (user_id, track_id)
);
CREATE INDEX IF NOT EXISTS idx_favorites_user ON favorites (user_id, created_at DESC);

-- 12. Listening History
CREATE TABLE IF NOT EXISTS listening_history (
  id               TEXT PRIMARY KEY,
  user_id          TEXT REFERENCES users(id) ON DELETE CASCADE,
  track_id         TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
  played_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  progress_seconds INTEGER NOT NULL DEFAULT 0,
  completed        BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS idx_history_user_time ON listening_history (user_id, played_at DESC);

-- 13. User Preferences
CREATE TABLE IF NOT EXISTS user_preferences (
  user_id           TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  theme             TEXT NOT NULL DEFAULT 'dark' CHECK (theme IN ('dark', 'light', 'system')),
  audio_quality     TEXT NOT NULL DEFAULT 'high' CHECK (audio_quality IN ('standard', 'high', 'lossless')),
  autoplay_next     BOOLEAN NOT NULL DEFAULT TRUE,
  crossfade_seconds INTEGER NOT NULL DEFAULT 0 CHECK (crossfade_seconds BETWEEN 0 AND 12),
  reduced_motion    BOOLEAN NOT NULL DEFAULT FALSE,
  updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- ROW-LEVEL SECURITY (RLS) POLICIES (SUPABASE / POSTGRESQL)
-- ============================================================================
ALTER TABLE playlists         ENABLE ROW LEVEL SECURITY;
ALTER TABLE playlist_tracks   ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_library      ENABLE ROW LEVEL SECURITY;
ALTER TABLE favorites         ENABLE ROW LEVEL SECURITY;
ALTER TABLE listening_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_preferences  ENABLE ROW LEVEL SECURITY;

-- Public catalog read policies
ALTER TABLE artists ENABLE ROW LEVEL SECURITY;
ALTER TABLE albums  ENABLE ROW LEVEL SECURITY;
ALTER TABLE tracks  ENABLE ROW LEVEL SECURITY;
ALTER TABLE genres  ENABLE ROW LEVEL SECURITY;

CREATE POLICY "public_read_artists" ON artists FOR SELECT USING (TRUE);
CREATE POLICY "public_read_albums"  ON albums  FOR SELECT USING (TRUE);
CREATE POLICY "public_read_tracks"  ON tracks  FOR SELECT USING (TRUE);
CREATE POLICY "public_read_genres"  ON genres  FOR SELECT USING (TRUE);

-- Ownership policies (when using Supabase auth.uid()::text)
CREATE POLICY "playlists_read_public_or_owner" ON playlists
  FOR SELECT USING (is_public = TRUE OR owner_id = auth.uid()::text);
CREATE POLICY "playlists_write_owner" ON playlists
  FOR ALL USING (owner_id = auth.uid()::text) WITH CHECK (owner_id = auth.uid()::text);

CREATE POLICY "playlist_tracks_owner_write" ON playlist_tracks
  FOR ALL USING (
    EXISTS (SELECT 1 FROM playlists p WHERE p.id = playlist_id AND p.owner_id = auth.uid()::text)
  );

CREATE POLICY "library_owner_only"     ON user_library      FOR ALL USING (user_id = auth.uid()::text);
CREATE POLICY "favorites_owner_only"   ON favorites         FOR ALL USING (user_id = auth.uid()::text);
CREATE POLICY "history_owner_only"     ON listening_history FOR ALL USING (user_id = auth.uid()::text);
CREATE POLICY "preferences_owner_only" ON user_preferences  FOR ALL USING (user_id = auth.uid()::text);
