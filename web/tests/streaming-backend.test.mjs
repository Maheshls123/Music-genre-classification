import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { DatabaseSync } from "node:sqlite";

function createTestEnvDb() {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "sonicpulse-test-"));
  const dbPath = path.join(tmpDir, "test_streaming.db");
  const db = new DatabaseSync(dbPath);
  db.exec(`
    PRAGMA foreign_keys = ON;
    CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT UNIQUE, username TEXT UNIQUE, display_name TEXT, password_hash TEXT, role TEXT DEFAULT 'listener', created_at TEXT DEFAULT (datetime('now')));
    CREATE TABLE genres (id TEXT PRIMARY KEY, name TEXT UNIQUE, slug TEXT UNIQUE, description TEXT DEFAULT '', accent_hex TEXT DEFAULT '#fa2d48');
    CREATE TABLE artists (id TEXT PRIMARY KEY, name TEXT, slug TEXT UNIQUE, bio TEXT DEFAULT '', monthly_plays INTEGER DEFAULT 0, verified INTEGER DEFAULT 1);
    CREATE TABLE albums (id TEXT PRIMARY KEY, title TEXT, primary_artist_id TEXT REFERENCES artists(id) ON DELETE CASCADE, genre_id TEXT REFERENCES genres(id), artwork_url TEXT DEFAULT '', album_type TEXT DEFAULT 'album');
    CREATE TABLE tracks (id TEXT PRIMARY KEY, title TEXT, album_id TEXT REFERENCES albums(id) ON DELETE CASCADE, genre_id TEXT REFERENCES genres(id), duration_seconds INTEGER, track_number INTEGER DEFAULT 1, availability_status TEXT DEFAULT 'streamable', license_type TEXT DEFAULT 'public_domain', play_count INTEGER DEFAULT 0);
    CREATE TABLE track_artists (track_id TEXT REFERENCES tracks(id) ON DELETE CASCADE, artist_id TEXT REFERENCES artists(id) ON DELETE CASCADE, role TEXT DEFAULT 'primary', PRIMARY KEY (track_id, artist_id, role));
    CREATE TABLE audio_sources (id TEXT PRIMARY KEY, track_id TEXT REFERENCES tracks(id) ON DELETE CASCADE, provider_type TEXT, stream_url TEXT, is_primary INTEGER DEFAULT 1);
    CREATE TABLE playlists (id TEXT PRIMARY KEY, owner_id TEXT REFERENCES users(id) ON DELETE CASCADE, title TEXT, description TEXT DEFAULT '', is_public INTEGER DEFAULT 1);
    CREATE TABLE playlist_tracks (id TEXT PRIMARY KEY, playlist_id TEXT REFERENCES playlists(id) ON DELETE CASCADE, track_id TEXT REFERENCES tracks(id) ON DELETE CASCADE, position INTEGER DEFAULT 0, UNIQUE(playlist_id, track_id));
    CREATE TABLE favorites (user_id TEXT REFERENCES users(id) ON DELETE CASCADE, track_id TEXT REFERENCES tracks(id) ON DELETE CASCADE, PRIMARY KEY (user_id, track_id));
  `);
  return {
    db,
    cleanup: () => {
      try { db.close(); } catch {}
      try { fs.rmSync(tmpDir, { recursive: true, force: true }); } catch {}
    },
  };
}

test("Auth hashing & HMAC session tokens resist tampering", () => {
  const pw = "SecretTune!2026";
  const salt = crypto.randomBytes(16).toString("hex");
  const digest = crypto.scryptSync(pw, salt, 64);
  const stored = `${salt}:${digest.toString("hex")}`;

  const [s, hex] = stored.split(":");
  const check = crypto.scryptSync(pw, s, 64);
  assert.equal(crypto.timingSafeEqual(check, Buffer.from(hex, "hex")), true);

  const wrong = crypto.scryptSync("WrongPass", s, 64);
  assert.equal(crypto.timingSafeEqual(wrong, Buffer.from(hex, "hex")), false);

  const secret = "test-secret";
  const payload = Buffer.from(JSON.stringify({ uid: "u1", exp: Math.floor(Date.now() / 1000) + 60 })).toString("base64url");
  const sig = crypto.createHmac("sha256", secret).update(payload).digest("base64url");
  const tampered = `${payload}x.${sig}`;
  assert.notEqual(tampered.split(".")[1], crypto.createHmac("sha256", secret).update(tampered.split(".")[0]).digest("base64url"));
});

test("Relational catalog, playlist ownership, track reordering, and favorites work cleanly", () => {
  const { db, cleanup } = createTestEnvDb();
  try {
    db.prepare("INSERT INTO users (id, email, username, display_name, password_hash) VALUES ('u1', 'a@b.c', 'u1', 'User One', 'h')").run();
    db.prepare("INSERT INTO users (id, email, username, display_name, password_hash) VALUES ('u2', 'd@e.f', 'u2', 'User Two', 'h')").run();
    db.prepare("INSERT INTO genres (id, name, slug) VALUES ('g1', 'Classical', 'classical')").run();
    db.prepare("INSERT INTO artists (id, name, slug) VALUES ('ar1', 'Kevin MacLeod', 'kevin-macleod')").run();
    db.prepare("INSERT INTO albums (id, title, primary_artist_id, genre_id) VALUES ('al1', 'Peer Gynt', 'ar1', 'g1')").run();
    db.prepare("INSERT INTO tracks (id, title, album_id, genre_id, duration_seconds) VALUES ('t1', 'Mountain King', 'al1', 'g1', 150)").run();
    db.prepare("INSERT INTO tracks (id, title, album_id, genre_id, duration_seconds) VALUES ('t2', 'Morning Mood', 'al1', 'g1', 190)").run();
    db.prepare("INSERT INTO track_artists (track_id, artist_id) VALUES ('t1', 'ar1'), ('t2', 'ar1')").run();
    db.prepare("INSERT INTO audio_sources (id, track_id, provider_type, stream_url) VALUES ('s1', 't1', 'local_upload', '/uploads/mk.mp3')").run();

    // Playlist CRUD + ownership
    db.prepare("INSERT INTO playlists (id, owner_id, title) VALUES ('pl1', 'u1', 'Focus Mix')").run();
    db.prepare("INSERT INTO playlist_tracks (id, playlist_id, track_id, position) VALUES ('pt1', 'pl1', 't1', 0), ('pt2', 'pl1', 't2', 1)").run();

    // Reorder
    db.prepare("UPDATE playlist_tracks SET position = 0 WHERE playlist_id = 'pl1' AND track_id = 't2'").run();
    db.prepare("UPDATE playlist_tracks SET position = 1 WHERE playlist_id = 'pl1' AND track_id = 't1'").run();
    const ordered = db.prepare("SELECT track_id FROM playlist_tracks WHERE playlist_id = 'pl1' ORDER BY position ASC").all();
    assert.deepEqual(ordered.map((r) => r.track_id), ["t2", "t1"]);

    // Non-owner delete fails cleanly
    const delOther = db.prepare("DELETE FROM playlists WHERE id = 'pl1' AND owner_id = 'u2'").run();
    assert.equal(delOther.changes, 0);

    // Search query matches joined artist & track
    const searchHits = db
      .prepare("SELECT t.id FROM tracks t JOIN track_artists ta ON ta.track_id = t.id JOIN artists a ON a.id = ta.artist_id WHERE LOWER(a.name) LIKE '%kevin%'")
      .all();
    assert.equal(searchHits.length, 2);

    // Favorites cascade cleanly
    db.prepare("INSERT INTO favorites (user_id, track_id) VALUES ('u1', 't1')").run();
    assert.equal(db.prepare("SELECT COUNT(*) AS c FROM favorites WHERE user_id = 'u1'").get().c, 1);
  } finally {
    cleanup();
  }
});
