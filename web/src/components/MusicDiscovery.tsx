"use client";

import React, { useEffect, useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { usePlayer } from "@/context/PlayerContext";
import { TrackRow } from "./TrackRow";
import type { Genre, Playlist, Track } from "@/types/music";

export function MusicDiscovery() {
  const { user } = useAuth();
  const { playTrack } = usePlayer();
  const [genres, setGenres] = useState<Genre[]>([]);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [playlists, setPlaylists] = useState<Playlist[]>([]);
  const [selectedGenre, setSelectedGenre] = useState<string>("");
  const [loudlyReady, setLoudlyReady] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [generating, setGenerating] = useState(false);
  const [providerMsg, setProviderMsg] = useState<string | null>(null);

  async function loadDiscovery(genreFilter = selectedGenre, syncLoudly = false) {
    try {
      const lr = await fetch(syncLoudly ? "/api/providers/loudly?sync=1" : "/api/providers/loudly", { cache: "no-store" });
      if (lr.ok) {
        const ld = (await lr.json()) as { configured: boolean; syncedCount?: number };
        setLoudlyReady(Boolean(ld.configured));
        if (ld.syncedCount && ld.syncedCount > 0) {
          setProviderMsg(`Synced ${ld.syncedCount} tracks from Loudly Music API.`);
        }
      }
    } catch {
      // ignore
    }
    const params = new URLSearchParams({ limit: "60" });
    if (genreFilter) params.set("genreId", genreFilter);
    const res = await fetch(`/api/home?${params.toString()}`, { cache: "no-store" });
    if (res.ok) {
      const d = (await res.json()) as {
        genres: Genre[];
        tracks: Track[];
        playlists: Playlist[];
      };
      setGenres(d.genres || []);
      setTracks(d.tracks || []);
      setPlaylists(d.playlists || []);
    }
  }

  useEffect(() => {
    void loadDiscovery(selectedGenre, true);
  }, [selectedGenre]);

  const filtered = tracks;

  async function handleGenerateLoudly(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim()) return;
    setGenerating(true);
    setProviderMsg(null);
    try {
      const res = await fetch("/api/providers/loudly", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: prompt.trim(), duration: 120 }),
      });
      const d = (await res.json()) as { error?: string; track?: Track };
      if (!res.ok || !d.track) throw new Error(d.error || "Loudly generation failed.");
      setTracks((prev) => [d.track!, ...prev]);
      setPrompt("");
      setProviderMsg(`Generated licensed MP3 "${d.track.title}" and started playback.`);
      await playTrack(d.track, [d.track, ...tracks]);
    } catch (err) {
      setProviderMsg(err instanceof Error ? err.message : "Generation failed.");
    } finally {
      setGenerating(false);
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Discover Music &amp; Genres</h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400">
          Browse genres across your open archive &amp; studio catalog or generate licensed royalty-free tracks via Loudly API.
        </p>
      </div>

      {/* Genre Chips */}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSelectedGenre("")}
          className={`rounded-full px-4 py-1.5 text-xs font-semibold border transition ${
            selectedGenre === ""
              ? "bg-rose-500 border-rose-500 text-white"
              : "border-zinc-200 dark:border-white/10 text-zinc-600 dark:text-zinc-300 hover:border-rose-500/40"
          }`}
        >
          All Genres
        </button>
        {genres.map((g) => (
          <button
            key={g.id}
            type="button"
            onClick={() => setSelectedGenre(g.id)}
            className={`rounded-full px-4 py-1.5 text-xs font-semibold border transition ${
              selectedGenre === g.id
                ? "bg-rose-500 border-rose-500 text-white"
                : "border-zinc-200 dark:border-white/10 text-zinc-600 dark:text-zinc-300 hover:border-rose-500/40"
            }`}
          >
            {g.name} ({g.trackCount ?? 0})
          </button>
        ))}
      </div>

      {/* Optional Authorized Loudly Studio Generator */}
      <section className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-5 space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-emerald-400" />
            <h2 className="text-sm font-bold">Licensed Loudly AI Audio Provider</h2>
          </div>
          <span
            className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full ${
              loudlyReady
                ? "bg-emerald-500/15 text-emerald-400"
                : "bg-zinc-500/15 text-zinc-400"
            }`}
          >
            {loudlyReady ? "API Key Active" : "Requires LOUDLY_API_KEY"}
          </span>
        </div>
        <form onSubmit={(e) => void handleGenerateLoudly(e)} className="flex flex-col sm:flex-row gap-2">
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe a mood or genre (e.g. calming ambient piano, 82 BPM)..."
            className="flex-1 rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3.5 py-2 text-sm focus:outline-none focus:border-rose-500"
          />
          <button
            type="submit"
            disabled={generating || !user || !loudlyReady}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-45 px-4 py-2 text-sm font-semibold text-white"
          >
            {generating && <Loader2 className="w-4 h-4 animate-spin" />}
            Generate Full MP3
          </button>
        </form>
        {!user && (
          <p className="text-xs text-zinc-400">
            Sign in to generate and save Loudly tracks to your catalog.
          </p>
        )}
        {providerMsg && <p className="text-xs text-emerald-400">{providerMsg}</p>}
      </section>

      {/* Filtered Tracks */}
      <section className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2">
        {filtered.length === 0 ? (
          <p className="p-8 text-center text-sm text-zinc-400">
            No tracks found in this genre yet.
          </p>
        ) : (
          filtered.map((t, i) => (
            <TrackRow key={t.id} track={t} index={i} queueContext={filtered} playlists={playlists} />
          ))
        )}
      </section>
    </div>
  );
}
