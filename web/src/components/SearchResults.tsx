"use client";

import React, { useEffect, useState } from "react";
import { AlbumCard } from "./AlbumCard";
import { ArtistCard } from "./ArtistCard";
import { PlaylistCard } from "./PlaylistCard";
import { TrackRow } from "./TrackRow";
import type { SearchResultsPayload } from "@/types/music";

export function SearchResults({ initialQuery }: { initialQuery: string }) {
  const [data, setData] = useState<SearchResultsPayload | null>(null);
  const [loading, setLoading] = useState(Boolean(initialQuery));
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const q = initialQuery.trim();
    if (!q) {
      setData(null);
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    (async () => {
      try {
        const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`, { cache: "no-store" });
        if (!res.ok) throw new Error("Search request failed.");
        const json = (await res.json()) as SearchResultsPayload;
        if (active) setData(json);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load search results.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [initialQuery]);

  if (!initialQuery.trim()) {
    return (
      <div className="rounded-2xl border border-zinc-200 dark:border-white/10 p-10 text-center text-sm text-zinc-400">
        Use the search bar above to find songs, artists, albums, genres, or playlists.
      </div>
    );
  }

  if (loading) {
    return <div className="p-8 text-sm text-zinc-400 animate-pulse">Searching catalog...</div>;
  }

  if (error || !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-400">
        {error || "Search unavailable."}
      </div>
    );
  }

  const total =
    data.tracks.length +
    data.artists.length +
    data.albums.length +
    data.genres.length +
    data.playlists.length;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold">Search Results for &ldquo;{data.query}&rdquo;</h1>
        <p className="text-sm text-zinc-500">{total} matching items found</p>
      </div>

      {total === 0 ? (
        <div className="rounded-2xl border border-zinc-200 dark:border-white/10 p-10 text-center text-sm text-zinc-400">
          No tracks, artists, albums, genres, or playlists matched your query.
        </div>
      ) : (
        <>
          {data.tracks.length > 0 && (
            <section className="space-y-2">
              <h2 className="text-base font-bold">Songs</h2>
              <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2">
                {data.tracks.map((t, i) => (
                  <TrackRow key={t.id} track={t} index={i} queueContext={data.tracks} />
                ))}
              </div>
            </section>
          )}

          {data.artists.length > 0 && (
            <section className="space-y-2">
              <h2 className="text-base font-bold">Artists</h2>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                {data.artists.map((a) => (
                  <ArtistCard key={a.id} artist={a} />
                ))}
              </div>
            </section>
          )}

          {data.albums.length > 0 && (
            <section className="space-y-2">
              <h2 className="text-base font-bold">Albums</h2>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                {data.albums.map((alb) => (
                  <AlbumCard key={alb.id} album={alb} />
                ))}
              </div>
            </section>
          )}

          {data.playlists.length > 0 && (
            <section className="space-y-2">
              <h2 className="text-base font-bold">Playlists</h2>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                {data.playlists.map((pl) => (
                  <PlaylistCard key={pl.id} playlist={pl} />
                ))}
              </div>
            </section>
          )}

          {data.genres.length > 0 && (
            <section className="space-y-2">
              <h2 className="text-base font-bold">Genres</h2>
              <div className="flex flex-wrap gap-2">
                {data.genres.map((g) => (
                  <span
                    key={g.id}
                    className="rounded-full border border-zinc-200 dark:border-white/10 px-4 py-1.5 text-xs font-semibold"
                  >
                    {g.name}
                  </span>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
