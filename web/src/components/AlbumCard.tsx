"use client";

import React from "react";
import Link from "next/link";
import { ArtworkCover } from "./ArtworkCover";
import type { Album } from "@/types/music";

export function AlbumCard({ album }: { album: Album }) {
  return (
    <Link
      href={`/albums/${album.id}`}
      className="group block rounded-2xl border border-zinc-200/70 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-3.5 transition hover:-translate-y-0.5 hover:border-rose-500/40 hover:shadow-lg"
    >
      <div className="relative aspect-square w-full overflow-hidden rounded-xl mb-3">
        <ArtworkCover
          src={album.artworkUrl}
          alt={`${album.title} cover`}
          seed={album.title}
          sizeClass="w-full h-full"
          roundedClass="rounded-xl"
        />
      </div>
      <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100 truncate group-hover:text-rose-500 transition">
        {album.title}
      </h3>
      <p className="text-xs text-zinc-500 dark:text-zinc-400 truncate mt-0.5">
        {album.primaryArtistName} &bull; {album.genreName}
      </p>
    </Link>
  );
}
