import crypto from "node:crypto";
import type { DatabaseSync } from "node:sqlite";
import { getDb, slugify } from "./db";
import type {
  Album,
  Artist,
  ArtistContributor,
  AudioSource,
  Genre,
  ListeningHistoryEntry,
  Playlist,
  PlaylistDetail,
  SearchResultsPayload,
  Track,
  UserPreferences,
} from "@/types/music";

interface RawTrackRow {
  id: string;
  title: string;
  album_id: string;
  album_title: string;
  genre_id: string | null;
  genre_name: string | null;
  duration_seconds: number;
  track_number: number;
  release_date: string | null;
  artwork_url: string | null;
  lyrics_text: string | null;
  bpm: number | null;
  explicit_content: number;
  availability_status: Track["availabilityStatus"];
  license_type: string;
  play_count: number;
}

function hydrateTracks(
  db: DatabaseSync,
  rows: RawTrackRow[],
  userId?: string | null
): Track[] {
  if (rows.length === 0) return [];
  const ids = rows.map((r) => r.id);
  const placeholders = ids.map(() => "?").join(",");

  const artistRows = db
    .prepare(
      `SELECT ta.track_id, a.id, a.name, a.slug, ta.role, a.image_url
       FROM track_artists ta
       JOIN artists a ON a.id = ta.artist_id
       WHERE ta.track_id IN (${placeholders})
       ORDER BY ta.position ASC`
    )
    .all(...ids) as Array<{
    track_id: string;
    id: string;
    name: string;
    slug: string;
    role: ArtistContributor["role"];
    image_url: string;
  }>;

  const sourceRows = db
    .prepare(
      `SELECT id, track_id, provider_type, stream_url, external_url, mime_type, bitrate_kbps, is_full_track, is_primary
       FROM audio_sources
       WHERE track_id IN (${placeholders})
       ORDER BY is_primary DESC`
    )
    .all(...ids) as Array<{
    id: string;
    track_id: string;
    provider_type: AudioSource["providerType"];
    stream_url: string;
    external_url: string;
    mime_type: string;
    bitrate_kbps: number;
    is_full_track: number;
    is_primary: number;
  }>;

  const favSet = new Set<string>();
  if (userId) {
    const favs = db
      .prepare(
        `SELECT track_id FROM favorites WHERE user_id = ? AND track_id IN (${placeholders})`
      )
      .all(userId, ...ids) as Array<{ track_id: string }>;
    for (const f of favs) favSet.add(f.track_id);
  }

  const artistsByTrack = new Map<string, ArtistContributor[]>();
  for (const ar of artistRows) {
    const list = artistsByTrack.get(ar.track_id) || [];
    list.push({
      id: ar.id,
      name: ar.name,
      slug: ar.slug,
      role: ar.role,
      imageUrl: ar.image_url,
    });
    artistsByTrack.set(ar.track_id, list);
  }

  const sourcesByTrack = new Map<string, AudioSource[]>();
  for (const s of sourceRows) {
    const list = sourcesByTrack.get(s.track_id) || [];
    list.push({
      id: s.id,
      trackId: s.track_id,
      providerType: s.provider_type,
      streamUrl: s.stream_url,
      externalUrl: s.external_url,
      mimeType: s.mime_type,
      bitrateKbps: s.bitrate_kbps,
      isFullTrack: Boolean(s.is_full_track),
      isPrimary: Boolean(s.is_primary),
    });
    sourcesByTrack.set(s.track_id, list);
  }

  return rows.map((r) => ({
    id: r.id,
    title: r.title,
    albumId: r.album_id,
    albumTitle: r.album_title || "Single",
    genreId: r.genre_id,
    genreName: r.genre_name || "Contemporary",
    durationSeconds: r.duration_seconds,
    trackNumber: r.track_number,
    releaseDate: r.release_date || "",
    artworkUrl: r.artwork_url || "",
    lyricsText: r.lyrics_text || "",
    bpm: r.bpm,
    explicitContent: Boolean(r.explicit_content),
    availabilityStatus: r.availability_status,
    licenseType: r.license_type,
    playCount: r.play_count,
    artists: artistsByTrack.get(r.id) || [],
    audioSources: sourcesByTrack.get(r.id) || [],
    isFavorite: favSet.has(r.id),
  }));
}

const BASE_TRACK_SELECT = `
  SELECT t.id, t.title, t.album_id, a.title AS album_title, t.genre_id, g.name AS genre_name,
         t.duration_seconds, t.track_number, t.release_date, t.artwork_url, t.lyrics_text,
         t.bpm, t.explicit_content, t.availability_status, t.license_type, t.play_count
  FROM tracks t
  JOIN albums a ON a.id = t.album_id
  LEFT JOIN genres g ON g.id = t.genre_id
`;

export function listTracks(
  opts: { genreId?: string; albumId?: string; artistId?: string; limit?: number } = {},
  userId?: string | null,
  dbOverride?: DatabaseSync
): Track[] {
  const db = dbOverride || getDb();
  const conds: string[] = [];
  const params: Array<string | number> = [];

  if (opts.genreId) {
    conds.push("t.genre_id = ?");
    params.push(opts.genreId);
  }
  if (opts.albumId) {
    conds.push("t.album_id = ?");
    params.push(opts.albumId);
  }
  if (opts.artistId) {
    conds.push(
      "EXISTS (SELECT 1 FROM track_artists ta WHERE ta.track_id = t.id AND ta.artist_id = ?)"
    );
    params.push(opts.artistId);
  }

  const where = conds.length ? `WHERE ${conds.join(" AND ")}` : "";
  const limit = Math.max(1, Math.min(100, opts.limit ?? 30));
  const rows = db
    .prepare(`${BASE_TRACK_SELECT} ${where} ORDER BY t.play_count DESC, t.track_number ASC LIMIT ?`)
    .all(...params, limit) as unknown as RawTrackRow[];
  return hydrateTracks(db, rows, userId);
}

export function getTrackById(
  trackId: string,
  userId?: string | null,
  dbOverride?: DatabaseSync
): Track | null {
  const db = dbOverride || getDb();
  const rows = db
    .prepare(`${BASE_TRACK_SELECT} WHERE t.id = ? LIMIT 1`)
    .all(trackId) as unknown as RawTrackRow[];
  return hydrateTracks(db, rows, userId)[0] || null;
}

export function listGenres(dbOverride?: DatabaseSync): Genre[] {
  const db = dbOverride || getDb();
  return db
    .prepare(
      `SELECT g.id, g.name, g.slug, g.description, g.accent_hex AS accentHex,
              (SELECT COUNT(*) FROM tracks t WHERE t.genre_id = g.id) AS trackCount
       FROM genres g
       ORDER BY trackCount DESC, g.name ASC`
    )
    .all() as unknown as Genre[];
}

export function listArtists(dbOverride?: DatabaseSync): Artist[] {
  const db = dbOverride || getDb();
  const rows = db
    .prepare(
      `SELECT id, name, slug, bio, country, image_url AS imageUrl, monthly_plays AS monthlyPlays, verified
       FROM artists ORDER BY monthly_plays DESC, name ASC`
    )
    .all() as Array<Omit<Artist, "verified"> & { verified: number }>;
  return rows.map((r) => ({ ...r, verified: Boolean(r.verified) }));
}

export function getArtistDetail(
  artistIdOrSlug: string,
  userId?: string | null,
  dbOverride?: DatabaseSync
) {
  const db = dbOverride || getDb();
  const row = db
    .prepare(
      `SELECT id, name, slug, bio, country, image_url AS imageUrl, monthly_plays AS monthlyPlays, verified
       FROM artists WHERE id = ? OR slug = ? LIMIT 1`
    )
    .get(artistIdOrSlug, artistIdOrSlug) as
    | (Omit<Artist, "verified"> & { verified: number })
    | undefined;
  if (!row) return null;

  const albums = listAlbums({ artistId: row.id }, db);
  const tracks = listTracks({ artistId: row.id, limit: 30 }, userId, db);
  let isFollowed = false;
  if (userId) {
    const hit = db
      .prepare(
        "SELECT 1 FROM user_library WHERE user_id = ? AND entity_type = 'artist' AND entity_id = ? LIMIT 1"
      )
      .get(userId, row.id);
    isFollowed = Boolean(hit);
  }
  return {
    artist: { ...row, verified: Boolean(row.verified) },
    albums,
    tracks,
    isFollowed,
  };
}

export function listAlbums(
  opts: { artistId?: string; genreId?: string; limit?: number } = {},
  dbOverride?: DatabaseSync
): Album[] {
  const db = dbOverride || getDb();
  const conds: string[] = [];
  const params: Array<string | number> = [];
  if (opts.artistId) {
    conds.push("al.primary_artist_id = ?");
    params.push(opts.artistId);
  }
  if (opts.genreId) {
    conds.push("al.genre_id = ?");
    params.push(opts.genreId);
  }
  const where = conds.length ? `WHERE ${conds.join(" AND ")}` : "";
  const limit = Math.max(1, Math.min(60, opts.limit ?? 24));
  return db
    .prepare(
      `SELECT al.id, al.title, al.primary_artist_id AS primaryArtistId, ar.name AS primaryArtistName,
              al.genre_id AS genreId, COALESCE(g.name, 'Studio') AS genreName,
              COALESCE(al.release_date, '') AS releaseDate, al.artwork_url AS artworkUrl,
              al.album_type AS albumType,
              (SELECT COUNT(*) FROM tracks t WHERE t.album_id = al.id) AS trackCount
       FROM albums al
       JOIN artists ar ON ar.id = al.primary_artist_id
       LEFT JOIN genres g ON g.id = al.genre_id
       ${where}
       ORDER BY al.created_at DESC LIMIT ?`
    )
    .all(...params, limit) as unknown as Album[];
}

export function getAlbumDetail(
  albumId: string,
  userId?: string | null,
  dbOverride?: DatabaseSync
) {
  const db = dbOverride || getDb();
  const album = db
    .prepare(
      `SELECT al.id, al.title, al.primary_artist_id AS primaryArtistId, ar.name AS primaryArtistName,
              al.genre_id AS genreId, COALESCE(g.name, 'Studio') AS genreName,
              COALESCE(al.release_date, '') AS releaseDate, al.artwork_url AS artworkUrl,
              al.album_type AS albumType
       FROM albums al
       JOIN artists ar ON ar.id = al.primary_artist_id
       LEFT JOIN genres g ON g.id = al.genre_id
       WHERE al.id = ? LIMIT 1`
    )
    .get(albumId) as Album | undefined;
  if (!album) return null;

  const tracks = listTracks({ albumId: album.id, limit: 50 }, userId, db);
  let isSaved = false;
  if (userId) {
    const hit = db
      .prepare(
        "SELECT 1 FROM user_library WHERE user_id = ? AND entity_type = 'album' AND entity_id = ? LIMIT 1"
      )
      .get(userId, album.id);
    isSaved = Boolean(hit);
  }
  return { album: { ...album, trackCount: tracks.length }, tracks, isSaved };
}

export function listPlaylists(
  userId?: string | null,
  dbOverride?: DatabaseSync
): Playlist[] {
  const db = dbOverride || getDb();
  const rows = db
    .prepare(
      `SELECT p.id, p.owner_id AS ownerId, u.display_name AS ownerName, p.title, p.description,
              p.artwork_url AS artworkUrl, p.is_public AS isPublic, p.created_at AS createdAt,
              p.updated_at AS updatedAt,
              (SELECT COUNT(*) FROM playlist_tracks pt WHERE pt.playlist_id = p.id) AS trackCount
       FROM playlists p
       JOIN users u ON u.id = p.owner_id
       WHERE p.is_public = 1 ${userId ? "OR p.owner_id = ?" : ""}
       ORDER BY CASE WHEN p.owner_id = ? THEN 0 ELSE 1 END, p.updated_at DESC`
    )
    .all(...(userId ? [userId, userId] : [""])) as Array<
    Omit<Playlist, "isPublic"> & { isPublic: number }
  >;
  return rows.map((r) => ({ ...r, isPublic: Boolean(r.isPublic) }));
}

export function getPlaylistDetail(
  playlistId: string,
  userId?: string | null,
  dbOverride?: DatabaseSync
): PlaylistDetail | null {
  const db = dbOverride || getDb();
  const pl = db
    .prepare(
      `SELECT p.id, p.owner_id AS ownerId, u.display_name AS ownerName, p.title, p.description,
              p.artwork_url AS artworkUrl, p.is_public AS isPublic, p.created_at AS createdAt,
              p.updated_at AS updatedAt
       FROM playlists p
       JOIN users u ON u.id = p.owner_id
       WHERE p.id = ? LIMIT 1`
    )
    .get(playlistId) as (Omit<Playlist, "isPublic" | "trackCount"> & { isPublic: number }) | undefined;

  if (!pl) return null;
  if (!pl.isPublic && pl.ownerId !== userId) return null;

  const trackRows = db
    .prepare(
      `SELECT t.id, t.title, t.album_id, a.title AS album_title, t.genre_id, g.name AS genre_name,
              t.duration_seconds, pt.position AS track_number, t.release_date, t.artwork_url,
              t.lyrics_text, t.bpm, t.explicit_content, t.availability_status, t.license_type, t.play_count
       FROM playlist_tracks pt
       JOIN tracks t ON t.id = pt.track_id
       JOIN albums a ON a.id = t.album_id
       LEFT JOIN genres g ON g.id = t.genre_id
       WHERE pt.playlist_id = ?
       ORDER BY pt.position ASC, pt.added_at ASC`
    )
    .all(playlistId) as unknown as RawTrackRow[];

  const tracks = hydrateTracks(db, trackRows, userId);
  return {
    ...pl,
    isPublic: Boolean(pl.isPublic),
    trackCount: tracks.length,
    tracks,
  };
}

export function createPlaylist(
  ownerId: string,
  data: { title: string; description?: string; artworkUrl?: string; isPublic?: boolean },
  dbOverride?: DatabaseSync
): Playlist {
  const db = dbOverride || getDb();
  const id = `pl_${crypto.randomBytes(6).toString("hex")}`;
  const title = data.title.trim();
  const desc = (data.description || "").trim();
  const art = (data.artworkUrl || "").trim();
  const pub = data.isPublic === false ? 0 : 1;

  db.prepare(
    "INSERT INTO playlists (id, owner_id, title, description, artwork_url, is_public) VALUES (?, ?, ?, ?, ?, ?)"
  ).run(id, ownerId, title, desc, art, pub);

  const detail = getPlaylistDetail(id, ownerId, db);
  return {
    id,
    ownerId,
    ownerName: detail?.ownerName || "",
    title,
    description: desc,
    artworkUrl: art,
    isPublic: Boolean(pub),
    trackCount: 0,
    createdAt: detail?.createdAt || new Date().toISOString(),
    updatedAt: detail?.updatedAt || new Date().toISOString(),
  };
}

export function updatePlaylist(
  playlistId: string,
  ownerId: string,
  updates: { title?: string; description?: string; artworkUrl?: string; isPublic?: boolean },
  dbOverride?: DatabaseSync
): PlaylistDetail | null {
  const db = dbOverride || getDb();
  const existing = db
    .prepare("SELECT owner_id FROM playlists WHERE id = ?")
    .get(playlistId) as { owner_id: string } | undefined;
  if (!existing || existing.owner_id !== ownerId) return null;

  const sets: string[] = ["updated_at = datetime('now')"];
  const params: Array<string | number> = [];
  if (typeof updates.title === "string" && updates.title.trim()) {
    sets.push("title = ?");
    params.push(updates.title.trim());
  }
  if (typeof updates.description === "string") {
    sets.push("description = ?");
    params.push(updates.description.trim());
  }
  if (typeof updates.artworkUrl === "string") {
    sets.push("artwork_url = ?");
    params.push(updates.artworkUrl.trim());
  }
  if (typeof updates.isPublic === "boolean") {
    sets.push("is_public = ?");
    params.push(updates.isPublic ? 1 : 0);
  }
  db.prepare(`UPDATE playlists SET ${sets.join(", ")} WHERE id = ?`).run(...params, playlistId);
  return getPlaylistDetail(playlistId, ownerId, db);
}

export function deletePlaylist(
  playlistId: string,
  ownerId: string,
  dbOverride?: DatabaseSync
): boolean {
  const db = dbOverride || getDb();
  const res = db
    .prepare("DELETE FROM playlists WHERE id = ? AND owner_id = ?")
    .run(playlistId, ownerId);
  return res.changes > 0;
}

export function addTrackToPlaylist(
  playlistId: string,
  trackId: string,
  userId: string,
  dbOverride?: DatabaseSync
): PlaylistDetail | null {
  const db = dbOverride || getDb();
  const existing = db
    .prepare("SELECT owner_id FROM playlists WHERE id = ?")
    .get(playlistId) as { owner_id: string } | undefined;
  if (!existing || existing.owner_id !== userId) return null;

  const maxRow = db
    .prepare("SELECT COALESCE(MAX(position), -1) AS maxPos FROM playlist_tracks WHERE playlist_id = ?")
    .get(playlistId) as { maxPos: number };
  const id = `pt_${crypto.randomBytes(6).toString("hex")}`;
  db.prepare(
    "INSERT OR IGNORE INTO playlist_tracks (id, playlist_id, track_id, position, added_by) VALUES (?, ?, ?, ?, ?)"
  ).run(id, playlistId, trackId, maxRow.maxPos + 1, userId);
  db.prepare("UPDATE playlists SET updated_at = datetime('now') WHERE id = ?").run(playlistId);
  return getPlaylistDetail(playlistId, userId, db);
}

export function removeTrackFromPlaylist(
  playlistId: string,
  trackId: string,
  userId: string,
  dbOverride?: DatabaseSync
): PlaylistDetail | null {
  const db = dbOverride || getDb();
  const existing = db
    .prepare("SELECT owner_id FROM playlists WHERE id = ?")
    .get(playlistId) as { owner_id: string } | undefined;
  if (!existing || existing.owner_id !== userId) return null;

  db.prepare("DELETE FROM playlist_tracks WHERE playlist_id = ? AND track_id = ?").run(
    playlistId,
    trackId
  );
  db.prepare("UPDATE playlists SET updated_at = datetime('now') WHERE id = ?").run(playlistId);
  return getPlaylistDetail(playlistId, userId, db);
}

export function reorderPlaylistTracks(
  playlistId: string,
  orderedTrackIds: string[],
  userId: string,
  dbOverride?: DatabaseSync
): PlaylistDetail | null {
  const db = dbOverride || getDb();
  const existing = db
    .prepare("SELECT owner_id FROM playlists WHERE id = ?")
    .get(playlistId) as { owner_id: string } | undefined;
  if (!existing || existing.owner_id !== userId) return null;

  const stmt = db.prepare(
    "UPDATE playlist_tracks SET position = ? WHERE playlist_id = ? AND track_id = ?"
  );
  orderedTrackIds.forEach((tid, index) => {
    stmt.run(index, playlistId, tid);
  });
  db.prepare("UPDATE playlists SET updated_at = datetime('now') WHERE id = ?").run(playlistId);
  return getPlaylistDetail(playlistId, userId, db);
}

export function toggleFavorite(
  userId: string,
  trackId: string,
  dbOverride?: DatabaseSync
): { isFavorite: boolean } {
  const db = dbOverride || getDb();
  const hit = db
    .prepare("SELECT 1 FROM favorites WHERE user_id = ? AND track_id = ?")
    .get(userId, trackId);
  if (hit) {
    db.prepare("DELETE FROM favorites WHERE user_id = ? AND track_id = ?").run(userId, trackId);
    return { isFavorite: false };
  }
  db.prepare("INSERT INTO favorites (user_id, track_id) VALUES (?, ?)").run(userId, trackId);
  return { isFavorite: true };
}

export function listFavorites(userId: string, dbOverride?: DatabaseSync): Track[] {
  const db = dbOverride || getDb();
  const rows = db
    .prepare(
      `SELECT t.id, t.title, t.album_id, a.title AS album_title, t.genre_id, g.name AS genre_name,
              t.duration_seconds, t.track_number, t.release_date, t.artwork_url, t.lyrics_text,
              t.bpm, t.explicit_content, t.availability_status, t.license_type, t.play_count
       FROM favorites f
       JOIN tracks t ON t.id = f.track_id
       JOIN albums a ON a.id = t.album_id
       LEFT JOIN genres g ON g.id = t.genre_id
       WHERE f.user_id = ?
       ORDER BY f.created_at DESC`
    )
    .all(userId) as unknown as RawTrackRow[];
  return hydrateTracks(db, rows, userId);
}

export function toggleLibraryItem(
  userId: string,
  entityType: "album" | "artist" | "playlist",
  entityId: string,
  dbOverride?: DatabaseSync
): { saved: boolean } {
  const db = dbOverride || getDb();
  const hit = db
    .prepare(
      "SELECT id FROM user_library WHERE user_id = ? AND entity_type = ? AND entity_id = ?"
    )
    .get(userId, entityType, entityId) as { id: string } | undefined;
  if (hit) {
    db.prepare("DELETE FROM user_library WHERE id = ?").run(hit.id);
    return { saved: false };
  }
  const id = `lib_${crypto.randomBytes(6).toString("hex")}`;
  db.prepare(
    "INSERT INTO user_library (id, user_id, entity_type, entity_id) VALUES (?, ?, ?, ?)"
  ).run(id, userId, entityType, entityId);
  return { saved: true };
}

export function listUserLibrary(userId: string, dbOverride?: DatabaseSync) {
  const db = dbOverride || getDb();
  const favTracks = listFavorites(userId, db);
  const playlists = listPlaylists(userId, db).filter((p) => p.ownerId === userId);
  const savedAlbumIds = db
    .prepare("SELECT entity_id FROM user_library WHERE user_id = ? AND entity_type = 'album'")
    .all(userId) as Array<{ entity_id: string }>;
  const followedArtistIds = db
    .prepare("SELECT entity_id FROM user_library WHERE user_id = ? AND entity_type = 'artist'")
    .all(userId) as Array<{ entity_id: string }>;

  const albums = listAlbums({ limit: 50 }, db).filter((al) =>
    savedAlbumIds.some((x) => x.entity_id === al.id)
  );
  const artists = listArtists(db).filter((ar) =>
    followedArtistIds.some((x) => x.entity_id === ar.id)
  );

  return {
    favorites: favTracks,
    playlists,
    albums,
    artists,
  };
}

export function recordListeningEvent(
  userId: string | null,
  trackId: string,
  progressSeconds = 0,
  completed = false,
  dbOverride?: DatabaseSync
) {
  const db = dbOverride || getDb();
  const id = `hist_${crypto.randomBytes(6).toString("hex")}`;
  db.prepare(
    "INSERT INTO listening_history (id, user_id, track_id, progress_seconds, completed) VALUES (?, ?, ?, ?, ?)"
  ).run(id, userId, trackId, Math.max(0, Math.round(progressSeconds)), completed ? 1 : 0);
  db.prepare("UPDATE tracks SET play_count = play_count + 1 WHERE id = ?").run(trackId);
}

export function listListeningHistory(
  userId: string | null,
  limit = 20,
  dbOverride?: DatabaseSync
): ListeningHistoryEntry[] {
  const db = dbOverride || getDb();
  const rows = db
    .prepare(
      `SELECT id, track_id, played_at, progress_seconds, completed
       FROM listening_history
       WHERE ${userId ? "user_id = ?" : "1=1"}
       ORDER BY played_at DESC LIMIT ?`
    )
    .all(...(userId ? [userId, limit] : [limit])) as Array<{
    id: string;
    track_id: string;
    played_at: string;
    progress_seconds: number;
    completed: number;
  }>;

  if (rows.length === 0) return [];
  const trackIds = Array.from(new Set(rows.map((r) => r.track_id)));
  const placeholders = trackIds.map(() => "?").join(",");
  const rawTracks = db
    .prepare(`${BASE_TRACK_SELECT} WHERE t.id IN (${placeholders})`)
    .all(...trackIds) as unknown as RawTrackRow[];
  const trackMap = new Map(hydrateTracks(db, rawTracks, userId).map((t) => [t.id, t]));

  return rows
    .map((r) => {
      const tr = trackMap.get(r.track_id);
      if (!tr) return null;
      return {
        id: r.id,
        trackId: r.track_id,
        playedAt: r.played_at,
        progressSeconds: r.progress_seconds,
        completed: Boolean(r.completed),
        track: tr,
      };
    })
    .filter((x): x is ListeningHistoryEntry => Boolean(x));
}

export function getRecommendations(
  userId?: string | null,
  dbOverride?: DatabaseSync
): { reason: string; tracks: Track[] } {
  const db = dbOverride || getDb();
  if (userId) {
    // Rule-based personalization from user's favorite genres + listening history
    const favGenres = db
      .prepare(
        `SELECT t.genre_id, COUNT(*) AS weight
         FROM (
           SELECT track_id FROM favorites WHERE user_id = ?
           UNION ALL
           SELECT track_id FROM listening_history WHERE user_id = ?
         ) u
         JOIN tracks t ON t.id = u.track_id
         WHERE t.genre_id IS NOT NULL
         GROUP BY t.genre_id
         ORDER BY weight DESC LIMIT 2`
      )
      .all(userId, userId) as Array<{ genre_id: string; weight: number }>;

    if (favGenres.length > 0) {
      const gIds = favGenres.map((g) => g.genre_id);
      const placeholders = gIds.map(() => "?").join(",");
      const rows = db
        .prepare(
          `${BASE_TRACK_SELECT} WHERE t.genre_id IN (${placeholders}) ORDER BY t.play_count DESC LIMIT 10`
        )
        .all(...gIds) as unknown as RawTrackRow[];
      if (rows.length > 0) {
        return {
          reason: "Based on your listening history & favorite genres",
          tracks: hydrateTracks(db, rows, userId),
        };
      }
    }
  }

  return {
    reason: "Popular studio & authorized catalog picks",
    tracks: listTracks({ limit: 10 }, userId, db),
  };
}

export function searchCatalog(
  query: string,
  userId?: string | null,
  dbOverride?: DatabaseSync
): SearchResultsPayload {
  const db = dbOverride || getDb();
  const q = query.trim();
  if (!q) {
    return { query: "", tracks: [], artists: [], albums: [], genres: [], playlists: [] };
  }
  const pat = `%${q.toLowerCase()}%`;

  const trackRows = db
    .prepare(
      `${BASE_TRACK_SELECT}
       WHERE LOWER(t.title) LIKE ?
          OR LOWER(a.title) LIKE ?
          OR LOWER(COALESCE(g.name, '')) LIKE ?
          OR EXISTS (
            SELECT 1 FROM track_artists ta
            JOIN artists ar ON ar.id = ta.artist_id
            WHERE ta.track_id = t.id AND LOWER(ar.name) LIKE ?
          )
       ORDER BY CASE WHEN LOWER(t.title) LIKE ? THEN 0 ELSE 1 END, t.play_count DESC
       LIMIT 20`
    )
    .all(pat, pat, pat, pat, `${q.toLowerCase()}%`) as unknown as RawTrackRow[];

  const artistRows = db
    .prepare(
      `SELECT id, name, slug, bio, country, image_url AS imageUrl, monthly_plays AS monthlyPlays, verified
       FROM artists WHERE LOWER(name) LIKE ? OR LOWER(bio) LIKE ?
       ORDER BY monthly_plays DESC LIMIT 12`
    )
    .all(pat, pat) as Array<Omit<Artist, "verified"> & { verified: number }>;

  const albumRows = db
    .prepare(
      `SELECT al.id, al.title, al.primary_artist_id AS primaryArtistId, ar.name AS primaryArtistName,
              al.genre_id AS genreId, COALESCE(g.name, 'Studio') AS genreName,
              COALESCE(al.release_date, '') AS releaseDate, al.artwork_url AS artworkUrl,
              al.album_type AS albumType
       FROM albums al
       JOIN artists ar ON ar.id = al.primary_artist_id
       LEFT JOIN genres g ON g.id = al.genre_id
       WHERE LOWER(al.title) LIKE ? OR LOWER(ar.name) LIKE ?
       LIMIT 12`
    )
    .all(pat, pat) as unknown as Album[];

  const genreRows = db
    .prepare(
      `SELECT id, name, slug, description, accent_hex AS accentHex
       FROM genres WHERE LOWER(name) LIKE ? OR LOWER(description) LIKE ?
       LIMIT 10`
    )
    .all(pat, pat) as unknown as Genre[];

  const playlistRows = db
    .prepare(
      `SELECT p.id, p.owner_id AS ownerId, u.display_name AS ownerName, p.title, p.description,
              p.artwork_url AS artworkUrl, p.is_public AS isPublic, p.created_at AS createdAt,
              p.updated_at AS updatedAt,
              (SELECT COUNT(*) FROM playlist_tracks pt WHERE pt.playlist_id = p.id) AS trackCount
       FROM playlists p
       JOIN users u ON u.id = p.owner_id
       WHERE (p.is_public = 1 ${userId ? "OR p.owner_id = ?" : ""})
         AND (LOWER(p.title) LIKE ? OR LOWER(p.description) LIKE ?)
       LIMIT 10`
    )
    .all(...(userId ? [userId, pat, pat] : [pat, pat])) as Array<
    Omit<Playlist, "isPublic"> & { isPublic: number }
  >;

  return {
    query: q,
    tracks: hydrateTracks(db, trackRows, userId),
    artists: artistRows.map((a) => ({ ...a, verified: Boolean(a.verified) })),
    albums: albumRows,
    genres: genreRows,
    playlists: playlistRows.map((p) => ({ ...p, isPublic: Boolean(p.isPublic) })),
  };
}

export function getUserPreferences(
  userId: string,
  dbOverride?: DatabaseSync
): UserPreferences {
  const db = dbOverride || getDb();
  const row = db
    .prepare(
      `SELECT user_id AS userId, theme, audio_quality AS audioQuality, autoplay_next AS autoplayNext,
              crossfade_seconds AS crossfadeSeconds, reduced_motion AS reducedMotion
       FROM user_preferences WHERE user_id = ?`
    )
    .get(userId) as
    | (Omit<UserPreferences, "autoplayNext" | "reducedMotion"> & {
        autoplayNext: number;
        reducedMotion: number;
      })
    | undefined;
  if (!row) {
    return {
      userId,
      theme: "dark",
      audioQuality: "high",
      autoplayNext: true,
      crossfadeSeconds: 0,
      reducedMotion: false,
    };
  }
  return {
    ...row,
    autoplayNext: Boolean(row.autoplayNext),
    reducedMotion: Boolean(row.reducedMotion),
  };
}

export function saveUserPreferences(
  userId: string,
  prefs: Partial<Omit<UserPreferences, "userId">>,
  dbOverride?: DatabaseSync
): UserPreferences {
  const db = dbOverride || getDb();
  const cur = getUserPreferences(userId, db);
  const next: UserPreferences = {
    userId,
    theme: prefs.theme || cur.theme,
    audioQuality: prefs.audioQuality || cur.audioQuality,
    autoplayNext: prefs.autoplayNext ?? cur.autoplayNext,
    crossfadeSeconds:
      typeof prefs.crossfadeSeconds === "number"
        ? Math.max(0, Math.min(12, Math.round(prefs.crossfadeSeconds)))
        : cur.crossfadeSeconds,
    reducedMotion: prefs.reducedMotion ?? cur.reducedMotion,
  };
  db.prepare(
    `INSERT INTO user_preferences (user_id, theme, audio_quality, autoplay_next, crossfade_seconds, reduced_motion, updated_at)
     VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
     ON CONFLICT(user_id) DO UPDATE SET
       theme = excluded.theme,
       audio_quality = excluded.audio_quality,
       autoplay_next = excluded.autoplay_next,
       crossfade_seconds = excluded.crossfade_seconds,
       reduced_motion = excluded.reduced_motion,
       updated_at = datetime('now')`
  ).run(
    userId,
    next.theme,
    next.audioQuality,
    next.autoplayNext ? 1 : 0,
    next.crossfadeSeconds,
    next.reducedMotion ? 1 : 0
  );
  return next;
}

export function upsertLoudlyGeneratedTrack(
  payload: {
    id?: string;
    title: string;
    genre?: string;
    duration?: number;
    bpm?: number;
    streamUrl: string;
    artworkUrl?: string;
    prompt?: string;
  },
  dbOverride?: DatabaseSync
): Track | null {
  const db = dbOverride || getDb();
  const artistId = "art_loudly_ai_studio";
  const albumId = "alb_loudly_royalty_free";
  db.prepare(
    "INSERT OR IGNORE INTO artists (id, name, slug, bio, country, image_url, monthly_plays, verified) VALUES (?, 'Loudly AI Studio', 'loudly-ai-studio', 'Royalty-free AI music compositions authorized through Loudly Music API.', 'Global', '', 95000, 1)"
  ).run(artistId);
  db.prepare(
    "INSERT OR IGNORE INTO albums (id, title, primary_artist_id, genre_id, release_date, artwork_url, album_type) VALUES (?, 'Loudly Studio Sessions', ?, 'gen_electronic', '2026-12-01', ?, 'compilation')"
  ).run(albumId, artistId, payload.artworkUrl || "");

  const gLower = (payload.genre || "").toLowerCase();
  const mappedGenreId =
    gLower.includes("class") || gLower.includes("orch")
      ? "gen_classical"
      : gLower.includes("hip") || gLower.includes("rap") || gLower.includes("trap")
        ? "gen_hiphop"
        : gLower.includes("pop")
          ? "gen_pop"
          : gLower.includes("ambient") || gLower.includes("chill") || gLower.includes("lo-fi")
            ? "gen_ambient"
            : gLower.includes("acoustic") || gLower.includes("folk") || gLower.includes("world")
              ? "gen_acoustic"
              : "gen_electronic";

  const trackId = payload.id
    ? `trk_ld_${slugify(payload.id).slice(0, 16)}`
    : `trk_ld_${crypto.randomBytes(6).toString("hex")}`;
  db.prepare(
    `INSERT OR REPLACE INTO tracks
      (id, title, album_id, genre_id, duration_seconds, track_number, release_date, artwork_url, lyrics_text, bpm, explicit_content, availability_status, license_type, play_count)
     VALUES (?, ?, ?, ?, ?, 1, '2026-12-05', ?, ?, ?, 0, 'streamable', 'loudly_licensed', 1)`
  ).run(
    trackId,
    payload.title,
    albumId,
    mappedGenreId,
    Math.max(15, Math.round(payload.duration || 60)),
    payload.artworkUrl || "",
    payload.prompt ? `[Loudly Royalty-Free AI Prompt]\n${payload.prompt}` : "",
    payload.bpm || 110
  );
  db.prepare("INSERT OR IGNORE INTO track_artists (track_id, artist_id, role, position) VALUES (?, ?, 'primary', 0)").run(
    trackId,
    artistId
  );
  db.prepare(
    "INSERT OR REPLACE INTO audio_sources (id, track_id, provider_type, stream_url, external_url, mime_type, bitrate_kbps, is_full_track, is_primary) VALUES (?, ?, 'loudly_api', ?, ?, 'audio/mpeg', 320, 1, 1)"
  ).run(`src_${trackId}`, trackId, payload.streamUrl, payload.streamUrl);

  return getTrackById(trackId, null, db);
}
