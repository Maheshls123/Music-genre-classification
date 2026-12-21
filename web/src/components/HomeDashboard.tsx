"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Play, Sparkles } from "lucide-react";
import { usePlayer } from "@/context/PlayerContext";
import { AlbumCard } from "./AlbumCard";
import { ArtistCard } from "./ArtistCard";
import { PlaylistCard } from "./PlaylistCard";
import { TrackRow } from "./TrackRow";
import type { Album, Artist, Genre, ListeningHistoryEntry, Playlist, Track } from "@/types/music";

interface HomePayload {
  recentlyPlayed: ListeningHistoryEntry[];
  recommendations: { reason: string; tracks: Track[] };
  tracks: Track[];
  albums: Album[];
  artists: Artist[];
  genres: Genre[];
  playlists: Playlist[];
}

export function HomeDashboard() {
  const { playTrack } = usePlayer();
  const [data, setData] = useState<HomePayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await fetch("/api/home", { cache: "no-store" });
        if (!res.ok) throw new Error("Failed loading home catalog.");
        const json = (await res.json()) as HomePayload;
        if (active) setData(json);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load catalog.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="space-y-6 animate-pulse" aria-busy="true">
        <div className="h-44 rounded-3xl bg-zinc-200 dark:bg-white/5" />
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-52 rounded-2xl bg-zinc-200 dark:bg-white/5" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-400">
        {error || "Catalog unavailable right now."}
      </div>
    );
  }

  const featured = data.tracks[0];
  const recentTracks = data.recentlyPlayed.map((h) => h.track);

  return (
    <div className="space-y-10">
      {/* Editorial Hero */}
      <section className="relative overflow-hidden rounded-3xl border border-zinc-200 dark:border-white/10 bg-gradient-to-br from-rose-500/15 via-zinc-900 to-black text-white p-6 sm:p-9 shadow-xl">
        <div className="max-w-2xl space-y-3">
          <div className="inline-flex items-center gap-1.5 rounded-full bg-rose-500/20 border border-rose-500/40 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-rose-300">
            <Sparkles className="w-3.5 h-3.5" /> Playable Studio &amp; World Library
          </div>
          <h1 className="text-2xl sm:text-4xl font-extrabold tracking-tight">
            Pure music playback across your open &amp; studio catalog.
          </h1>
          <p className="text-sm text-zinc-300">
            Stream GTZAN reference tracks, Creative Commons &amp; Public Domain world music, studio uploads, and Loudly AI tracks with zero playback interruptions across navigation.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            {featured ? (
              <button
                type="button"
                onClick={() => void playTrack(featured, data.tracks)}
                className="inline-flex items-center gap-2 rounded-full bg-rose-500 hover:bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-rose-500/30 transition"
              >
                <Play className="w-4 h-4 fill-white" /> Listen Now: {featured.title}
              </button>
            ) : (
              <Link
                href="/discover"
                className="inline-flex items-center gap-2 rounded-full bg-rose-500 hover:bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-rose-500/30 transition"
              >
                <Sparkles className="w-4 h-4" /> Explore Genres &amp; Loudly Studio
              </Link>
            )}
            <Link
              href="/discover"
              className="inline-flex items-center rounded-full border border-white/20 bg-white/10 hover:bg-white/15 px-5 py-2.5 text-sm font-semibold text-white transition"
            >
              Explore Genres
            </Link>
          </div>
        </div>
      </section>

      {/* Recently Played */}
      {recentTracks.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold">Continue Listening</h2>
            <Link href="/library" className="text-xs font-semibold text-rose-500 hover:underline">
              View history
            </Link>
          </div>
          <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2">
            {recentTracks.slice(0, 4).map((t, i) => (
              <TrackRow
                key={`${t.id}-${i}`}
                track={t}
                index={i}
                queueContext={recentTracks}
                playlists={data.playlists}
              />
            ))}
          </div>
        </section>
      )}

      {/* Rule-Based Personalized Recommendations */}
      <section className="space-y-3">
        <div>
          <h2 className="text-lg font-bold">Recommended Tracks</h2>
          <p className="text-xs text-zinc-500 dark:text-zinc-400">
            {data.recommendations.reason}
          </p>
        </div>
        <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2">
          {data.recommendations.tracks.slice(0, 6).map((t, i) => (
            <TrackRow
              key={t.id}
              track={t}
              index={i}
              queueContext={data.recommendations.tracks}
              playlists={data.playlists}
            />
          ))}
        </div>
      </section>

      {/* Albums */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold">Featured Albums &amp; Collections</h2>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
          {data.albums.map((alb) => (
            <AlbumCard key={alb.id} album={alb} />
          ))}
        </div>
      </section>

      {/* Playlists */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold">Curated &amp; User Playlists</h2>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
          {data.playlists.map((pl) => (
            <PlaylistCard key={pl.id} playlist={pl} />
          ))}
        </div>
      </section>

      {/* Popular Artists */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold">Featured Artists</h2>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
          {data.artists.map((ar) => (
            <ArtistCard key={ar.id} artist={ar} />
          ))}
        </div>
      </section>
    </div>
  );
}
