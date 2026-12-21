"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Heart, ListPlus, Pause, Play, Plus } from "lucide-react";
import { usePlayer } from "@/context/PlayerContext";
import { useAuth } from "@/context/AuthContext";
import { ArtworkCover } from "./ArtworkCover";
import { formatDuration } from "@/lib/format";
import type { Playlist, Track } from "@/types/music";

interface TrackRowProps {
  track: Track;
  index?: number;
  queueContext?: Track[];
  playlists?: Playlist[];
  onFavoriteToggled?: (trackId: string, isFavorite: boolean) => void;
  onRemoveFromPlaylist?: (trackId: string) => void;
}

export function TrackRow({
  track,
  index,
  queueContext,
  playlists = [],
  onFavoriteToggled,
  onRemoveFromPlaylist,
}: TrackRowProps) {
  const { currentTrack, playback, playTrack, togglePlay, addToQueue } = usePlayer();
  const { user } = useAuth();
  const [fav, setFav] = useState<boolean>(Boolean(track.isFavorite));
  const [pickerOpen, setPickerOpen] = useState(false);
  const [statusNote, setStatusNote] = useState<string | null>(null);

  const isCurrent = currentTrack?.id === track.id;
  const isPlaying = isCurrent && playback.status === "playing";
  const artistNames = track.artists.map((a) => a.name).join(", ") || "Studio Artist";

  async function handlePlay() {
    if (isCurrent) {
      await togglePlay();
    } else {
      await playTrack(track, queueContext);
    }
  }

  async function handleFav(e: React.MouseEvent) {
    e.stopPropagation();
    if (!user) {
      setStatusNote("Sign in to favorite songs.");
      setTimeout(() => setStatusNote(null), 2200);
      return;
    }
    const prev = fav;
    setFav(!prev);
    try {
      const res = await fetch("/api/favorites", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ trackId: track.id }),
      });
      if (!res.ok) throw new Error("Failed");
      const data = (await res.json()) as { isFavorite: boolean };
      setFav(data.isFavorite);
      onFavoriteToggled?.(track.id, data.isFavorite);
    } catch {
      setFav(prev);
      setStatusNote("Could not update favorite.");
    }
  }

  async function handleAddToPlaylist(playlistId: string) {
    setPickerOpen(false);
    try {
      const res = await fetch(`/api/playlists/${playlistId}/tracks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ trackId: track.id }),
      });
      if (!res.ok) throw new Error();
      setStatusNote("Added to playlist.");
    } catch {
      setStatusNote("Only playlist owners can add tracks.");
    } finally {
      setTimeout(() => setStatusNote(null), 2200);
    }
  }

  const badgeLabel =
    track.availabilityStatus === "streamable"
      ? track.licenseType === "public_domain"
        ? "Public Domain"
        : track.licenseType === "loudly_licensed"
        ? "Loudly MP3"
        : "Full Audio"
      : track.availabilityStatus === "preview_only"
      ? "30s Preview"
      : "External Link";

  return (
    <div
      className={`group relative flex items-center gap-3 rounded-xl px-3 py-2.5 transition ${
        isCurrent
          ? "bg-rose-500/12 border border-rose-500/30"
          : "hover:bg-zinc-200/60 dark:hover:bg-white/5 border border-transparent"
      }`}
    >
      <div className="w-6 text-center text-xs text-zinc-500 shrink-0 hidden sm:block">
        {isPlaying ? (
          <span className="inline-block w-2 h-2 rounded-full bg-rose-500 animate-pulse" />
        ) : (
          index !== undefined ? index + 1 : track.trackNumber
        )}
      </div>

      <button
        type="button"
        onClick={() => void handlePlay()}
        aria-label={isPlaying ? `Pause ${track.title}` : `Play ${track.title}`}
        className="relative shrink-0 rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
      >
        <ArtworkCover
          src={track.artworkUrl}
          alt={track.title}
          seed={track.title}
          sizeClass="w-11 h-11"
        />
        <span
          className={`absolute inset-0 flex items-center justify-center rounded-lg bg-black/55 text-white transition ${
            isCurrent ? "opacity-100" : "opacity-0 group-hover:opacity-100"
          }`}
        >
          {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4 ml-0.5" />}
        </span>
      </button>

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void handlePlay()}
            className={`text-left text-sm font-semibold truncate ${
              isCurrent ? "text-rose-500" : "text-zinc-900 dark:text-zinc-100"
            }`}
          >
            {track.title}
          </button>
          <span className="hidden md:inline-block rounded-full border border-zinc-300/60 dark:border-white/10 px-2 py-0.5 text-[10px] font-medium text-zinc-500 dark:text-zinc-400">
            {badgeLabel}
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400 truncate">
          {track.artists[0] ? (
            <Link href={`/artists/${track.artists[0].id}`} className="hover:underline truncate">
              {artistNames}
            </Link>
          ) : (
            <span className="truncate">{artistNames}</span>
          )}
          <span>&bull;</span>
          <Link href={`/albums/${track.albumId}`} className="hover:underline truncate">
            {track.albumTitle}
          </Link>
        </div>
        {statusNote && (
          <p className="text-[11px] text-rose-400 mt-0.5" role="status">
            {statusNote}
          </p>
        )}
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        <button
          type="button"
          onClick={() => {
            addToQueue(track);
            setStatusNote("Added to queue.");
            setTimeout(() => setStatusNote(null), 1800);
          }}
          aria-label={`Add ${track.title} to queue`}
          title="Add to queue"
          className="p-2 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-200/70 dark:hover:bg-white/10"
        >
          <ListPlus className="w-4 h-4" />
        </button>

        <button
          type="button"
          onClick={(e) => void handleFav(e)}
          aria-label={fav ? `Remove ${track.title} from favorites` : `Favorite ${track.title}`}
          aria-pressed={fav}
          className={`p-2 rounded-lg transition ${
            fav
              ? "text-rose-500"
              : "text-zinc-500 hover:text-rose-500 hover:bg-zinc-200/70 dark:hover:bg-white/10"
          }`}
        >
          <Heart className={`w-4 h-4 ${fav ? "fill-rose-500" : ""}`} />
        </button>

        {playlists.length > 0 && (
          <div className="relative">
            <button
              type="button"
              onClick={() => setPickerOpen((o) => !o)}
              aria-label={`Add ${track.title} to playlist`}
              className="p-2 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-200/70 dark:hover:bg-white/10"
            >
              <Plus className="w-4 h-4" />
            </button>
            {pickerOpen && (
              <div className="absolute right-0 bottom-full mb-1 z-30 w-48 rounded-xl border border-zinc-200 dark:border-white/15 bg-white dark:bg-zinc-900 p-1.5 shadow-xl">
                <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                  Add to Playlist
                </div>
                {playlists.map((pl) => (
                  <button
                    key={pl.id}
                    type="button"
                    onClick={() => void handleAddToPlaylist(pl.id)}
                    className="w-full text-left px-2.5 py-1.5 text-xs rounded-lg text-zinc-800 dark:text-zinc-200 hover:bg-rose-500/15 truncate"
                  >
                    {pl.title}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {onRemoveFromPlaylist && (
          <button
            type="button"
            onClick={() => onRemoveFromPlaylist(track.id)}
            className="text-xs px-2 py-1 rounded-md text-zinc-400 hover:text-rose-400"
          >
            Remove
          </button>
        )}

        <span className="w-10 text-right text-xs text-zinc-500 tabular-nums hidden sm:inline">
          {formatDuration(track.durationSeconds)}
        </span>
      </div>
    </div>
  );
}
