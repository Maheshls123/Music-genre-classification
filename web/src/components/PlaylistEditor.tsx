"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowDown, ArrowUp, Play, Save, Trash2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { usePlayer } from "@/context/PlayerContext";
import { ArtworkCover } from "./ArtworkCover";
import { TrackRow } from "./TrackRow";
import type { PlaylistDetail } from "@/types/music";

export function PlaylistEditor({ playlistId }: { playlistId: string }) {
  const router = useRouter();
  const { user } = useAuth();
  const { playTrack } = usePlayer();
  const [playlist, setPlaylist] = useState<PlaylistDetail | null>(null);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [artworkUrl, setArtworkUrl] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await fetch(`/api/playlists/${playlistId}`, { cache: "no-store" });
    if (!res.ok) {
      setError("Playlist not found or private.");
      return;
    }
    const d = (await res.json()) as { playlist: PlaylistDetail };
    setPlaylist(d.playlist);
    setTitle(d.playlist.title);
    setDescription(d.playlist.description);
    setArtworkUrl(d.playlist.artworkUrl);
  }, [playlistId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) {
    return <div className="p-8 text-sm text-rose-400">{error}</div>;
  }
  if (!playlist) {
    return <div className="p-8 text-sm text-zinc-400">Loading playlist...</div>;
  }

  const isOwner = Boolean(user && user.id === playlist.ownerId);

  async function handleSaveMeta(e: React.FormEvent) {
    e.preventDefault();
    const res = await fetch(`/api/playlists/${playlistId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, description, artworkUrl }),
    });
    if (res.ok) {
      const d = (await res.json()) as { playlist: PlaylistDetail };
      setPlaylist(d.playlist);
      setEditing(false);
    }
  }

  async function handleRemoveTrack(trackId: string) {
    const res = await fetch(`/api/playlists/${playlistId}/tracks?trackId=${encodeURIComponent(trackId)}`, {
      method: "DELETE",
    });
    if (res.ok) {
      const d = (await res.json()) as { playlist: PlaylistDetail };
      setPlaylist(d.playlist);
    }
  }

  async function handleMove(idx: number, delta: number) {
    if (!playlist) return;
    const nextIdx = idx + delta;
    if (nextIdx < 0 || nextIdx >= playlist.tracks.length) return;
    const ids = playlist.tracks.map((t) => t.id);
    const [m] = ids.splice(idx, 1);
    ids.splice(nextIdx, 0, m);

    const res = await fetch(`/api/playlists/${playlistId}/tracks`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ orderedTrackIds: ids }),
    });
    if (res.ok) {
      const d = (await res.json()) as { playlist: PlaylistDetail };
      setPlaylist(d.playlist);
    }
  }

  async function handleDeletePlaylist() {
    const res = await fetch(`/api/playlists/${playlistId}`, { method: "DELETE" });
    if (res.ok) router.push("/library");
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row gap-6 items-start sm:items-end rounded-3xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-6">
        <ArtworkCover
          src={playlist.artworkUrl}
          alt={playlist.title}
          seed={playlist.title}
          sizeClass="w-36 h-36 sm:w-44 sm:h-44"
          roundedClass="rounded-2xl"
        />
        <div className="space-y-2 flex-1 min-w-0">
          <div className="text-xs font-semibold uppercase tracking-widest text-rose-500">
            Playlist &bull; {playlist.isPublic ? "Public" : "Private"}
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold truncate">{playlist.title}</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            {playlist.description || `By ${playlist.ownerName || "Listener"}`} &bull; {playlist.trackCount} tracks
          </p>
          <div className="flex flex-wrap gap-2 pt-2">
            {playlist.tracks.length > 0 && (
              <button
                type="button"
                onClick={() => void playTrack(playlist.tracks[0], playlist.tracks)}
                className="inline-flex items-center gap-2 rounded-full bg-rose-500 hover:bg-rose-600 px-5 py-2 text-sm font-semibold text-white"
              >
                <Play className="w-4 h-4 fill-white" /> Play All
              </button>
            )}
            {isOwner && (
              <>
                <button
                  type="button"
                  onClick={() => setEditing((v) => !v)}
                  className="rounded-full border border-zinc-300 dark:border-white/15 px-4 py-2 text-xs font-semibold"
                >
                  {editing ? "Cancel" : "Edit Playlist"}
                </button>
                <button
                  type="button"
                  onClick={() => void handleDeletePlaylist()}
                  className="inline-flex items-center gap-1 rounded-full border border-rose-500/30 text-rose-400 px-4 py-2 text-xs font-semibold hover:bg-rose-500/10"
                >
                  <Trash2 className="w-3.5 h-3.5" /> Delete
                </button>
              </>
            )}
          </div>
        </div>
      </div>

      {editing && isOwner && (
        <form
          onSubmit={(e) => void handleSaveMeta(e)}
          className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-4 space-y-3"
        >
          <div className="grid sm:grid-cols-2 gap-3">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Playlist Title"
              className="rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-sm"
            />
            <input
              type="url"
              value={artworkUrl}
              onChange={(e) => setArtworkUrl(e.target.value)}
              placeholder="Custom Artwork URL (https://...)"
              className="rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-sm"
            />
          </div>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Playlist Description"
            className="w-full rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-4 py-2 text-xs font-semibold text-white"
          >
            <Save className="w-3.5 h-3.5" /> Save Changes
          </button>
        </form>
      )}

      <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2 space-y-1">
        {playlist.tracks.length === 0 ? (
          <p className="p-8 text-center text-sm text-zinc-400">
            This playlist has no tracks yet. Click + on any track row to add it here.
          </p>
        ) : (
          playlist.tracks.map((t, idx) => (
            <div key={t.id} className="flex items-center gap-1">
              <div className="flex-1 min-w-0">
                <TrackRow
                  track={t}
                  index={idx}
                  queueContext={playlist.tracks}
                  onRemoveFromPlaylist={isOwner ? (id) => void handleRemoveTrack(id) : undefined}
                />
              </div>
              {isOwner && (
                <div className="flex items-center gap-0.5 pr-2">
                  <button
                    type="button"
                    disabled={idx === 0}
                    onClick={() => void handleMove(idx, -1)}
                    aria-label="Move track up"
                    className="p-1.5 text-zinc-400 hover:text-white disabled:opacity-30"
                  >
                    <ArrowUp className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={idx === playlist.tracks.length - 1}
                    onClick={() => void handleMove(idx, 1)}
                    aria-label="Move track down"
                    className="p-1.5 text-zinc-400 hover:text-white disabled:opacity-30"
                  >
                    <ArrowDown className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
