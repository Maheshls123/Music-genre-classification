"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Bookmark, BookmarkCheck, Play } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { usePlayer } from "@/context/PlayerContext";
import { ArtworkCover } from "./ArtworkCover";
import { TrackRow } from "./TrackRow";
import type { Album, Track } from "@/types/music";

interface AlbumDetailPayload {
  album: Album;
  tracks: Track[];
  isSaved: boolean;
}

export function AlbumPage({ albumId }: { albumId: string }) {
  const { user } = useAuth();
  const { playTrack } = usePlayer();
  const [data, setData] = useState<AlbumDetailPayload | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    (async () => {
      const res = await fetch(`/api/albums/${albumId}`, { cache: "no-store" });
      if (res.ok) {
        const d = (await res.json()) as AlbumDetailPayload;
        setData(d);
        setSaved(d.isSaved);
      }
    })();
  }, [albumId]);

  if (!data) return <div className="p-8 text-sm text-zinc-400">Loading album...</div>;

  async function toggleSave() {
    if (!user || !data) return;
    const res = await fetch("/api/library", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entityType: "album", entityId: data.album.id }),
    });
    if (res.ok) {
      const d = (await res.json()) as { saved: boolean };
      setSaved(d.saved);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row gap-6 items-start sm:items-end rounded-3xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-6">
        <ArtworkCover
          src={data.album.artworkUrl}
          alt={data.album.title}
          seed={data.album.title}
          sizeClass="w-40 h-40"
          roundedClass="rounded-2xl"
        />
        <div className="space-y-2 flex-1">
          <div className="text-xs font-semibold uppercase tracking-widest text-rose-500">
            {data.album.albumType} &bull; {data.album.genreName}
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold">{data.album.title}</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            <Link href={`/artists/${data.album.primaryArtistId}`} className="hover:underline font-medium">
              {data.album.primaryArtistName}
            </Link>{" "}
            &bull; {data.tracks.length} tracks
          </p>
          <div className="flex flex-wrap gap-2 pt-2">
            {data.tracks[0] && (
              <button
                type="button"
                onClick={() => void playTrack(data.tracks[0], data.tracks)}
                className="inline-flex items-center gap-2 rounded-full bg-rose-500 hover:bg-rose-600 px-5 py-2 text-sm font-semibold text-white"
              >
                <Play className="w-4 h-4 fill-white" /> Play Album
              </button>
            )}
            {user && (
              <button
                type="button"
                onClick={() => void toggleSave()}
                className="inline-flex items-center gap-1.5 rounded-full border border-zinc-300 dark:border-white/15 px-4 py-2 text-xs font-semibold"
              >
                {saved ? <BookmarkCheck className="w-4 h-4 text-rose-500" /> : <Bookmark className="w-4 h-4" />}
                {saved ? "Saved in Library" : "Save Album"}
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/50 p-2">
        {data.tracks.map((t, i) => (
          <TrackRow key={t.id} track={t} index={i} queueContext={data.tracks} />
        ))}
      </div>
    </div>
  );
}
