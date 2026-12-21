"use client";

import React from "react";
import { ArrowDown, ArrowUp, Trash2, X } from "lucide-react";
import { usePlayer } from "@/context/PlayerContext";
import { ArtworkCover } from "./ArtworkCover";
import { formatDuration } from "@/lib/format";

export function PlaybackQueue() {
  const {
    queue,
    queueIndex,
    queueOpen,
    setQueueOpen,
    playTrack,
    removeFromQueue,
    reorderQueue,
    clearQueue,
  } = usePlayer();

  if (!queueOpen) return null;

  return (
    <aside
      aria-label="Playback Queue"
      className="fixed right-3 bottom-24 z-40 w-80 max-w-[calc(100vw-24px)] max-h-[65vh] rounded-2xl border border-zinc-200 dark:border-white/15 bg-white/95 dark:bg-zinc-900/95 backdrop-blur-xl shadow-2xl flex flex-col overflow-hidden"
    >
      <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-200 dark:border-white/10">
        <div>
          <h3 className="text-sm font-bold text-zinc-900 dark:text-white">Up Next</h3>
          <p className="text-[11px] text-zinc-500">{queue.length} queued tracks</p>
        </div>
        <div className="flex items-center gap-2">
          {queue.length > 1 && (
            <button
              type="button"
              onClick={clearQueue}
              className="text-[11px] font-medium text-zinc-400 hover:text-rose-500"
            >
              Clear
            </button>
          )}
          <button
            type="button"
            onClick={() => setQueueOpen(false)}
            aria-label="Close queue"
            className="p-1 text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="overflow-y-auto p-2 space-y-1">
        {queue.length === 0 ? (
          <p className="p-6 text-center text-xs text-zinc-400">
            Your playback queue is empty. Select any track to listen.
          </p>
        ) : (
          queue.map((track, idx) => {
            const active = idx === queueIndex;
            return (
              <div
                key={`${track.id}-${idx}`}
                className={`flex items-center gap-2 rounded-xl px-2 py-2 ${
                  active ? "bg-rose-500/15 border border-rose-500/30" : "hover:bg-zinc-100 dark:hover:bg-white/5"
                }`}
              >
                <button
                  type="button"
                  onClick={() => void playTrack(track, queue)}
                  className="flex items-center gap-2.5 flex-1 min-w-0 text-left"
                >
                  <ArtworkCover src={track.artworkUrl} alt={track.title} seed={track.title} sizeClass="w-9 h-9" />
                  <div className="min-w-0">
                    <div className={`text-xs font-semibold truncate ${active ? "text-rose-500" : "text-zinc-900 dark:text-zinc-100"}`}>
                      {track.title}
                    </div>
                    <div className="text-[11px] text-zinc-500 truncate">
                      {track.artists.map((a) => a.name).join(", ") || "Artist"} &bull; {formatDuration(track.durationSeconds)}
                    </div>
                  </div>
                </button>
                <div className="flex items-center gap-0.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => reorderQueue(idx, idx - 1)}
                    disabled={idx === 0}
                    aria-label="Move up"
                    className="p-1 text-zinc-400 hover:text-zinc-900 dark:hover:text-white disabled:opacity-30"
                  >
                    <ArrowUp className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => reorderQueue(idx, idx + 1)}
                    disabled={idx === queue.length - 1}
                    aria-label="Move down"
                    className="p-1 text-zinc-400 hover:text-zinc-900 dark:hover:text-white disabled:opacity-30"
                  >
                    <ArrowDown className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => removeFromQueue(idx)}
                    aria-label={`Remove ${track.title} from queue`}
                    className="p-1 text-zinc-400 hover:text-rose-500"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}
