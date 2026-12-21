"use client";

import React, { useState } from "react";
import { Disc3 } from "lucide-react";
import { artworkGradient } from "@/lib/format";

interface ArtworkCoverProps {
  src?: string;
  alt: string;
  seed?: string;
  sizeClass?: string;
  roundedClass?: string;
}

export function ArtworkCover({
  src,
  alt,
  seed,
  sizeClass = "w-12 h-12",
  roundedClass = "rounded-lg",
}: ArtworkCoverProps) {
  const [failed, setFailed] = useState(false);
  const grad = artworkGradient(seed || alt || "music");

  if (src && !failed) {
    return (
      <img
        src={src}
        alt={alt}
        loading="lazy"
        onError={() => setFailed(true)}
        className={`${sizeClass} ${roundedClass} object-cover shrink-0 bg-zinc-800`}
      />
    );
  }

  return (
    <div
      aria-label={alt}
      className={`${sizeClass} ${roundedClass} shrink-0 bg-gradient-to-br ${grad} flex items-center justify-center text-white/90 shadow-inner`}
    >
      <Disc3 className="w-1/2 h-1/2 opacity-85" />
    </div>
  );
}
