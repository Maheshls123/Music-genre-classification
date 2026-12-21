"use client";

import React, { useEffect, useState } from "react";
import { BadgeCheck, Play, UserCheck, UserPlus } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { usePlayer } from "@/context/PlayerContext";
import { AlbumCard } from "./AlbumCard";
import { ArtworkCover } from "./ArtworkCover";
import { TrackRow } from "./TrackRow";
import type { Album, Artist, Track } from "@/types/music";

interface ArtistDetailPayload {
  artist: Artist;
  albums: Album[];
  tracks: Track[];
  isFollowed: boolean;
}

export function ArtistPage({ artistId }: { artistId: string }) {
  const { user } = useAuth();
  const { playTrack } = usePlayer();
  const [data, setData] = useState<ArtistDetailPayload | null>(null);
  const [followed, setFollowed] = useState(false);

  useEffect(() => {
    (async () => {
      const res = await fetch(`/api/artists/${artistId}`, { cache: "no-store" });
      if (res.ok) {
        const d = (await res.json()) as ArtistDetailPayload;
        setData(d);
        setFollowed(d.isFollowed);
      }
    })();
  }, [artistId]);

  if (!data) return <div className="p-8 text-sm text-zinc-400">Loading artist...</div>;

  async function toggleFollow() {
    if (!user || !data) return;
    const res = await fetch("/api/library", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entityType: "artist", entityId: data.artist.id }),
    });
    if (res.ok) {
      const d = (await res.json()) as { saved: boolean };
      setFollowed(d.saved);
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row gap-6 items-center sm:items-end rounded-3xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-6">
        <ArtworkCover
          src={data.artist.imageUrl}
          alt={data.artist.name}
          seed={data.artist.name}
          sizeClass="w-36 h-36"
          roundedClass="rounded-full"
        />
        <div className="text-center sm:text-left space-y-2 flex-1">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-400">
            {data.artist.verified && <BadgeCheck className="w-4 h-4" />} Verified Artist
          </div>
          <h1 className="text-3xl font-extrabold">{data.artist.name}</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400 max-w-2xl">
            {data.artist.bio} &bull; {data.artist.monthlyPlays.toLocaleString()} plays
          </p>
          <div className="flex flex-wrap justify-center sm:justify-start gap-2 pt-2">
            {data.tracks[0] && (
              <button
                type="button"
                onClick={() => void playTrack(data.tracks[0], data.tracks)}
                className="inline-flex items-center gap-2 rounded-full bg-rose-500 hover:bg-rose-600 px-5 py-2 text-sm font-semibold text-white"
              >
                <Play className="w-4 h-4 fill-white" /> Play Top Tracks
              </button>
            )}
            {user && (
              <button
                type="button"
                onClick={() => void toggleFollow()}
                className="inline-flex items-center gap-1.5 rounded-full border border-zinc-300 dark:border-white/15 px-4 py-2 text-xs font-semibold"
              >
                {followed ? <UserCheck className="w-4 h-4 text-rose-500" /> : <UserPlus className="w-4 h-4" />}
                {followed ? "Following" : "Follow Artist"}
              </button>
            )}
          </div>
        </div>
      </div>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Popular Tracks</h2>
        <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2">
          {data.tracks.map((t, i) => (
            <TrackRow key={t.id} track={t} index={i} queueContext={data.tracks} />
          ))}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Albums &amp; Releases</h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {data.albums.map((alb) => (
            <AlbumCard key={alb.id} album={alb} />
          ))}
        </div>
      </section>
    </div>
  );
}
