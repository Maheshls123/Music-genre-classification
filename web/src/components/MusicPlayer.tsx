"use client";

import React from "react";
import {
  ChevronDown,
  ChevronUp,
  FileText,
  ListMusic,
  Loader2,
  Pause,
  Play,
  Repeat,
  Repeat1,
  Shuffle,
  SkipBack,
  SkipForward,
  Volume2,
  VolumeX,
} from "lucide-react";
import { usePlayer } from "@/context/PlayerContext";
import { ArtworkCover } from "./ArtworkCover";
import { formatDuration } from "@/lib/format";

export function MusicPlayer() {
  const {
    currentTrack,
    playback,
    repeatMode,
    shuffle,
    queueOpen,
    lyricsOpen,
    expandedOpen,
    togglePlay,
    playNext,
    playPrevious,
    seekTo,
    setVolume,
    toggleRepeat,
    toggleShuffle,
    setQueueOpen,
    setLyricsOpen,
    setExpandedOpen,
  } = usePlayer();

  const duration = playback.duration || currentTrack?.durationSeconds || 0;
  const pct = duration > 0 ? Math.min(100, (playback.currentTime / duration) * 100) : 0;
  const artistNames =
    currentTrack?.artists.map((a) => a.name).join(", ") || "Select a track to play";

  return (
    <>
      {expandedOpen && currentTrack && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Expanded Player"
          className="fixed inset-0 z-50 bg-zinc-950/95 backdrop-blur-2xl text-white flex flex-col justify-between p-6 md:p-10"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-widest text-rose-400">
              Now Playing &bull; {currentTrack.genreName}
            </span>
            <button
              type="button"
              onClick={() => setExpandedOpen(false)}
              aria-label="Minimize expanded player"
              className="p-2 rounded-full bg-white/10 hover:bg-white/20"
            >
              <ChevronDown className="w-5 h-5" />
            </button>
          </div>

          <div className="mx-auto flex flex-col items-center text-center max-w-md w-full gap-6 my-auto">
            <ArtworkCover
              src={currentTrack.artworkUrl}
              alt={currentTrack.title}
              seed={currentTrack.title}
              sizeClass="w-56 h-56 sm:w-64 sm:h-64"
              roundedClass="rounded-3xl"
            />
            <div className="w-full">
              <h2 className="text-2xl font-bold truncate">{currentTrack.title}</h2>
              <p className="text-sm text-zinc-400 mt-1 truncate">
                {artistNames} &bull; {currentTrack.albumTitle}
              </p>
              {playback.errorMessage && (
                <p className="text-xs text-rose-400 mt-2" role="alert">
                  {playback.errorMessage}
                </p>
              )}
            </div>

            <div className="w-full space-y-2">
              <input
                type="range"
                aria-label="Seek track position"
                min={0}
                max={duration || 100}
                step={0.5}
                value={playback.currentTime}
                onChange={(e) => seekTo(Number(e.target.value))}
                className="w-full accent-rose-500 cursor-pointer"
              />
              <div className="flex justify-between text-xs text-zinc-400 tabular-nums">
                <span>{formatDuration(playback.currentTime)}</span>
                <span>{formatDuration(duration)}</span>
              </div>
            </div>

            <div className="flex items-center justify-center gap-6">
              <button
                type="button"
                onClick={toggleShuffle}
                aria-label="Toggle shuffle"
                className={`p-2 rounded-full ${shuffle ? "text-rose-500" : "text-zinc-400 hover:text-white"}`}
              >
                <Shuffle className="w-5 h-5" />
              </button>
              <button
                type="button"
                onClick={() => void playPrevious()}
                aria-label="Previous track"
                className="p-2 text-zinc-200 hover:text-white"
              >
                <SkipBack className="w-6 h-6" />
              </button>
              <button
                type="button"
                onClick={() => void togglePlay()}
                aria-label={playback.status === "playing" ? "Pause" : "Play"}
                className="w-14 h-14 rounded-full bg-rose-500 hover:bg-rose-600 text-white flex items-center justify-center shadow-lg shadow-rose-500/35"
              >
                {playback.status === "loading" ? (
                  <Loader2 className="w-6 h-6 animate-spin" />
                ) : playback.status === "playing" ? (
                  <Pause className="w-6 h-6" />
                ) : (
                  <Play className="w-6 h-6 ml-0.5" />
                )}
              </button>
              <button
                type="button"
                onClick={() => void playNext()}
                aria-label="Next track"
                className="p-2 text-zinc-200 hover:text-white"
              >
                <SkipForward className="w-6 h-6" />
              </button>
              <button
                type="button"
                onClick={toggleRepeat}
                aria-label={`Repeat mode: ${repeatMode}`}
                className={`p-2 rounded-full ${repeatMode !== "off" ? "text-rose-500" : "text-zinc-400 hover:text-white"}`}
              >
                {repeatMode === "one" ? <Repeat1 className="w-5 h-5" /> : <Repeat className="w-5 h-5" />}
              </button>
            </div>
          </div>

          <div className="flex items-center justify-center gap-4 text-xs text-zinc-400">
            <span>License: {currentTrack.licenseType}</span>
            <span>&bull;</span>
            <span>Buffered: {playback.bufferedPercent}%</span>
          </div>
        </div>
      )}

      <footer
        aria-label="Persistent Audio Player"
        className="fixed bottom-0 left-0 right-0 z-40 h-20 border-t border-zinc-200 dark:border-white/10 bg-white/95 dark:bg-zinc-950/95 backdrop-blur-2xl px-3 sm:px-6 flex items-center justify-between gap-3"
      >
        {/* Top thin seek line for compact view */}
        <div
          className="absolute top-0 left-0 right-0 h-0.5 bg-zinc-200 dark:bg-white/10 pointer-events-none"
          aria-hidden="true"
        >
          <div className="h-full bg-rose-500 transition-all duration-200" style={{ width: `${pct}%` }} />
        </div>

        {/* Left: Artwork + Track Info */}
        <div className="flex items-center gap-3 min-w-0 flex-1 sm:max-w-xs">
          <ArtworkCover
            src={currentTrack?.artworkUrl}
            alt={currentTrack?.title || "No audio loaded"}
            seed={currentTrack?.title || "idle"}
            sizeClass="w-12 h-12"
          />
          <div className="min-w-0 flex-1">
            <div className="text-sm font-semibold text-zinc-900 dark:text-white truncate">
              {currentTrack ? currentTrack.title : "No Track Playing"}
            </div>
            <div className="text-xs text-zinc-500 dark:text-zinc-400 truncate">
              {playback.errorMessage ? (
                <span className="text-rose-400">{playback.errorMessage}</span>
              ) : (
                artistNames
              )}
            </div>
          </div>
          {currentTrack && (
            <button
              type="button"
              onClick={() => setExpandedOpen(true)}
              aria-label="Expand player"
              className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
            >
              <ChevronUp className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Center: Controls & Scrub */}
        <div className="flex flex-col items-center gap-1.5 flex-1 max-w-lg">
          <div className="flex items-center gap-3 sm:gap-4">
            <button
              type="button"
              onClick={toggleShuffle}
              aria-label="Toggle shuffle"
              className={`hidden sm:inline-flex p-1.5 rounded-lg ${
                shuffle ? "text-rose-500" : "text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
              }`}
            >
              <Shuffle className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => void playPrevious()}
              disabled={!currentTrack}
              aria-label="Previous track"
              className="p-1.5 text-zinc-600 dark:text-zinc-300 hover:text-zinc-900 dark:hover:text-white disabled:opacity-35"
            >
              <SkipBack className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => void togglePlay()}
              disabled={!currentTrack}
              aria-label={playback.status === "playing" ? "Pause audio" : "Play audio"}
              className="w-9 h-9 rounded-full bg-rose-500 hover:bg-rose-600 disabled:opacity-40 text-white flex items-center justify-center shadow"
            >
              {playback.status === "loading" ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : playback.status === "playing" ? (
                <Pause className="w-4 h-4" />
              ) : (
                <Play className="w-4 h-4 ml-0.5" />
              )}
            </button>
            <button
              type="button"
              onClick={() => void playNext()}
              disabled={!currentTrack}
              aria-label="Next track"
              className="p-1.5 text-zinc-600 dark:text-zinc-300 hover:text-zinc-900 dark:hover:text-white disabled:opacity-35"
            >
              <SkipForward className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={toggleRepeat}
              aria-label={`Repeat: ${repeatMode}`}
              className={`hidden sm:inline-flex p-1.5 rounded-lg ${
                repeatMode !== "off"
                  ? "text-rose-500"
                  : "text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
              }`}
            >
              {repeatMode === "one" ? <Repeat1 className="w-4 h-4" /> : <Repeat className="w-4 h-4" />}
            </button>
          </div>

          <div className="hidden sm:flex items-center gap-2 w-full">
            <span className="text-[11px] text-zinc-400 tabular-nums w-9 text-right">
              {formatDuration(playback.currentTime)}
            </span>
            <input
              type="range"
              aria-label="Track playback progress"
              min={0}
              max={duration || 100}
              step={0.5}
              value={playback.currentTime}
              disabled={!currentTrack}
              onChange={(e) => seekTo(Number(e.target.value))}
              className="w-full h-1 accent-rose-500 cursor-pointer"
            />
            <span className="text-[11px] text-zinc-400 tabular-nums w-9">
              {formatDuration(duration)}
            </span>
          </div>
        </div>

        {/* Right: Lyrics, Queue, Volume */}
        <div className="hidden md:flex items-center justify-end gap-2 w-56">
          <button
            type="button"
            onClick={() => {
              setQueueOpen(false);
              setLyricsOpen(!lyricsOpen);
            }}
            aria-label="Toggle lyrics and notes"
            className={`p-2 rounded-lg ${
              lyricsOpen ? "text-rose-500 bg-rose-500/10" : "text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
            }`}
          >
            <FileText className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => {
              setLyricsOpen(false);
              setQueueOpen(!queueOpen);
            }}
            aria-label="Toggle playback queue"
            className={`p-2 rounded-lg ${
              queueOpen ? "text-rose-500 bg-rose-500/10" : "text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
            }`}
          >
            <ListMusic className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setVolume(playback.volume, !playback.muted)}
            aria-label={playback.muted ? "Unmute" : "Mute"}
            className="p-1.5 text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
          >
            {playback.muted || playback.volume === 0 ? (
              <VolumeX className="w-4 h-4" />
            ) : (
              <Volume2 className="w-4 h-4" />
            )}
          </button>
          <input
            type="range"
            aria-label="Volume"
            min={0}
            max={1}
            step={0.02}
            value={playback.muted ? 0 : playback.volume}
            onChange={(e) => setVolume(Number(e.target.value), false)}
            className="w-20 h-1 accent-rose-500 cursor-pointer"
          />
        </div>
      </footer>
    </>
  );
}
