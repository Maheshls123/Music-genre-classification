"use client";

import React from "react";
import { X } from "lucide-react";
import { usePlayer } from "@/context/PlayerContext";

export function LyricsPanel() {
  const { currentTrack, lyricsOpen, setLyricsOpen } = usePlayer();

  if (!lyricsOpen || !currentTrack) return null;

  return (
    <aside
      aria-label="Track Lyrics & Credits"
      className="fixed right-3 bottom-24 z-40 w-80 max-w-[calc(100vw-24px)] max-h-[65vh] rounded-2xl border border-zinc-200 dark:border-white/15 bg-white/95 dark:bg-zinc-900/95 backdrop-blur-xl shadow-2xl flex flex-col overflow-hidden"
    >
      <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-200 dark:border-white/10">
        <div className="min-w-0">
          <h3 className="text-sm font-bold text-zinc-900 dark:text-white truncate">
            {currentTrack.title}
          </h3>
          <p className="text-[11px] text-zinc-500 truncate">
            Notes, Lyrics &amp; License ({currentTrack.licenseType})
          </p>
        </div>
        <button
          type="button"
          onClick={() => setLyricsOpen(false)}
          aria-label="Close lyrics panel"
          className="p-1 text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
      <div className="p-4 overflow-y-auto text-sm leading-relaxed whitespace-pre-line text-zinc-700 dark:text-zinc-200">
        {currentTrack.lyricsText || "No lyrics submitted for this studio recording."}
      </div>
    </aside>
  );
}
