"use client";

import React from "react";
import Link from "next/link";
import { BadgeCheck } from "lucide-react";
import { ArtworkCover } from "./ArtworkCover";
import type { Artist } from "@/types/music";

export function ArtistCard({ artist }: { artist: Artist }) {
  return (
    <Link
      href={`/artists/${artist.id}`}
      className="group flex flex-col items-center text-center rounded-2xl border border-zinc-200/70 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-4 transition hover:-translate-y-0.5 hover:border-rose-500/40 hover:shadow-lg"
    >
      <ArtworkCover
        src={artist.imageUrl}
        alt={artist.name}
        seed={artist.name}
        sizeClass="w-24 h-24"
        roundedClass="rounded-full"
      />
      <div className="mt-3 flex items-center gap-1 max-w-full">
        <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100 truncate group-hover:text-rose-500">
          {artist.name}
        </h3>
        {artist.verified && <BadgeCheck className="w-3.5 h-3.5 text-sky-400 shrink-0" />}
      </div>
      <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-0.5">
        {artist.monthlyPlays.toLocaleString()} plays
      </p>
    </Link>
  );
}
