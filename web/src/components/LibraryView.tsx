"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Plus } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { AlbumCard } from "./AlbumCard";
import { ArtistCard } from "./ArtistCard";
import { PlaylistCard } from "./PlaylistCard";
import { TrackRow } from "./TrackRow";
import type { Album, Artist, ListeningHistoryEntry, Playlist, Track } from "@/types/music";

interface LibraryPayload {
  favorites: Track[];
  playlists: Playlist[];
  albums: Album[];
  artists: Artist[];
}

export function LibraryView() {
  const { user, loading: authLoading } = useAuth();
  const [library, setLibrary] = useState<LibraryPayload | null>(null);
  const [history, setHistory] = useState<ListeningHistoryEntry[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadLibrary = useCallback(async () => {
    try {
      const hRes = await fetch("/api/history", { cache: "no-store" });
      if (hRes.ok) {
        const hd = (await hRes.json()) as { history: ListeningHistoryEntry[] };
        setHistory(hd.history || []);
      }
      if (!user) return;
      const res = await fetch("/api/library", { cache: "no-store" });
      if (res.ok) {
        setLibrary((await res.json()) as LibraryPayload);
      }
    } catch {
      setError("Failed loading library.");
    }
  }, [user]);

  useEffect(() => {
    if (!authLoading) void loadLibrary();
  }, [authLoading, loadLibrary]);

  async function handleCreatePlaylist(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    setError(null);
    const res = await fetch("/api/playlists", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: title.trim(), description: description.trim() }),
    });
    if (!res.ok) {
      const d = (await res.json()) as { error?: string };
      setError(d.error || "Could not create playlist.");
      return;
    }
    setTitle("");
    setDescription("");
    await loadLibrary();
  }

  if (authLoading) {
    return <div className="p-8 text-sm text-zinc-400">Loading your library...</div>;
  }

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Your Music Library</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Manage your playlists, favorited tracks, saved albums, and listening history.
          </p>
        </div>
      </div>

      {!user ? (
        <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-8 text-center space-y-3">
          <h2 className="text-lg font-bold">Sign in to save your library</h2>
          <p className="text-sm text-zinc-500 max-w-md mx-auto">
            Create playlists, favorite tracks, follow artists, and sync listening preferences across sessions. Guest browsing and audio playback remain available without an account.
          </p>
          <Link
            href="/auth"
            className="inline-flex items-center rounded-full bg-rose-500 hover:bg-rose-600 px-5 py-2 text-sm font-semibold text-white"
          >
            Sign in or Create Account
          </Link>
        </div>
      ) : (
        <>
          {/* Create Playlist */}
          <form
            onSubmit={(e) => void handleCreatePlaylist(e)}
            className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-4 flex flex-col sm:flex-row gap-3 items-stretch sm:items-center"
          >
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="New playlist title..."
              className="flex-1 rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3.5 py-2 text-sm focus:outline-none focus:border-rose-500"
            />
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Description (optional)"
              className="flex-1 rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3.5 py-2 text-sm focus:outline-none focus:border-rose-500"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-rose-500 hover:bg-rose-600 px-4 py-2 text-sm font-semibold text-white shrink-0"
            >
              <Plus className="w-4 h-4" /> Create Playlist
            </button>
          </form>
          {error && <p className="text-xs text-rose-400">{error}</p>}

          {/* Playlists */}
          <section className="space-y-3">
            <h2 className="text-lg font-bold">Your Playlists</h2>
            {!library || library.playlists.length === 0 ? (
              <p className="text-sm text-zinc-400">No playlists created yet.</p>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
                {library.playlists.map((pl) => (
                  <PlaylistCard key={pl.id} playlist={pl} />
                ))}
              </div>
            )}
          </section>

          {/* Favorite Songs */}
          <section className="space-y-3">
            <h2 className="text-lg font-bold">Favorite Songs</h2>
            <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2">
              {!library || library.favorites.length === 0 ? (
                <p className="p-6 text-center text-sm text-zinc-400">
                  Tap the heart icon on any track to save it here.
                </p>
              ) : (
                library.favorites.map((t, i) => (
                  <TrackRow
                    key={t.id}
                    track={t}
                    index={i}
                    queueContext={library.favorites}
                    playlists={library.playlists}
                    onFavoriteToggled={() => void loadLibrary()}
                  />
                ))
              )}
            </div>
          </section>

          {/* Saved Albums */}
          {library && library.albums.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-lg font-bold">Saved Albums</h2>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
                {library.albums.map((al) => (
                  <AlbumCard key={al.id} album={al} />
                ))}
              </div>
            </section>
          )}

          {/* Followed Artists */}
          {library && library.artists.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-lg font-bold">Followed Artists</h2>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
                {library.artists.map((ar) => (
                  <ArtistCard key={ar.id} artist={ar} />
                ))}
              </div>
            </section>
          )}
        </>
      )}

      {/* Listening History (Works for active sessions too) */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold">Listening History</h2>
        <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2">
          {history.length === 0 ? (
            <p className="p-6 text-center text-sm text-zinc-400">
              Your recently played tracks will appear here.
            </p>
          ) : (
            history.slice(0, 12).map((h, i) => (
              <TrackRow key={h.id} track={h.track} index={i} queueContext={history.map((x) => x.track)} />
            ))
          )}
        </div>
      </section>
    </div>
  );
}
