"use client";

import React from "react";
import Link from "next/link";
import { ListMusic } from "lucide-react";
import { ArtworkCover } from "./ArtworkCover";
import type { Playlist } from "@/types/music";

export function PlaylistCard({ playlist }: { playlist: Playlist }) {
  return (
    <Link
      href={`/playlists/${playlist.id}`}
      className="group block rounded-2xl border border-zinc-200/70 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-3.5 transition hover:-translate-y-0.5 hover:border-rose-500/40 hover:shadow-lg"
    >
      <div className="relative aspect-square w-full overflow-hidden rounded-xl mb-3">
        <ArtworkCover
          src={playlist.artworkUrl}
          alt={playlist.title}
          seed={playlist.title}
          sizeClass="w-full h-full"
          roundedClass="rounded-xl"
        />
        <span className="absolute bottom-2 right-2 inline-flex items-center gap-1 rounded-full bg-black/75 px-2 py-0.5 text-[10px] font-semibold text-white">
          <ListMusic className="w-3 h-3" /> {playlist.trackCount}
        </span>
      </div>
      <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100 truncate group-hover:text-rose-500">
        {playlist.title}
      </h3>
      <p className="text-xs text-zinc-500 dark:text-zinc-400 truncate mt-0.5">
        {playlist.ownerName || "Curated"} &bull; {playlist.isPublic ? "Public" : "Private"}
      </p>
    </Link>
  );
}
