"use client";

import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { HtmlAudioProvider } from "@/lib/audio/HtmlAudioProvider";
import type { PlaybackState, RepeatMode, Track } from "@/types/music";

interface PlayerContextValue {
  currentTrack: Track | null;
  queue: Track[];
  queueIndex: number;
  playback: PlaybackState;
  repeatMode: RepeatMode;
  shuffle: boolean;
  queueOpen: boolean;
  lyricsOpen: boolean;
  expandedOpen: boolean;
  playTrack: (track: Track, newQueue?: Track[]) => Promise<void>;
  togglePlay: () => Promise<void>;
  playNext: () => Promise<void>;
  playPrevious: () => Promise<void>;
  seekTo: (seconds: number) => void;
  setVolume: (volume: number, muted?: boolean) => void;
  toggleRepeat: () => void;
  toggleShuffle: () => void;
  addToQueue: (track: Track) => void;
  removeFromQueue: (index: number) => void;
  reorderQueue: (fromIdx: number, toIdx: number) => void;
  clearQueue: () => void;
  setQueueOpen: (open: boolean) => void;
  setLyricsOpen: (open: boolean) => void;
  setExpandedOpen: (open: boolean) => void;
}

const PlayerContext = createContext<PlayerContextValue | null>(null);

export function PlayerProvider({ children }: { children: React.ReactNode }) {
  const [currentTrack, setCurrentTrack] = useState<Track | null>(null);
  const [queue, setQueue] = useState<Track[]>([]);
  const [queueIndex, setQueueIndex] = useState<number>(-1);
  const [repeatMode, setRepeatMode] = useState<RepeatMode>("off");
  const [shuffle, setShuffle] = useState<boolean>(false);
  const [queueOpen, setQueueOpen] = useState<boolean>(false);
  const [lyricsOpen, setLyricsOpen] = useState<boolean>(false);
  const [expandedOpen, setExpandedOpen] = useState<boolean>(false);
  const [playback, setPlayback] = useState<PlaybackState>({
    status: "idle",
    currentTime: 0,
    duration: 0,
    bufferedPercent: 0,
    volume: 0.85,
    muted: false,
    errorMessage: null,
  });

  const providerRef = useRef<HtmlAudioProvider | null>(null);
  const latestRef = useRef({ currentTrack, queue, queueIndex, repeatMode, shuffle });
  latestRef.current = { currentTrack, queue, queueIndex, repeatMode, shuffle };

  const logHistory = useCallback((trackId: string, progressSeconds = 0, completed = false) => {
    fetch("/api/history", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ trackId, progressSeconds, completed }),
    }).catch(() => {});
  }, []);

  const loadAndStartTrack = useCallback(
    async (track: Track) => {
      setCurrentTrack(track);
      const prov = providerRef.current;
      if (!prov) return;
      await prov.loadTrack(track, 0);
      await prov.play();
      logHistory(track.id, 0, false);
    },
    [logHistory]
  );

  const playNext = useCallback(async () => {
    const { queue: q, queueIndex: idx, repeatMode: rep, shuffle: shuf, currentTrack: cur } =
      latestRef.current;
    if (rep === "one" && cur) {
      providerRef.current?.seek(0);
      await providerRef.current?.play();
      return;
    }
    if (q.length === 0) return;

    let nextIdx = idx + 1;
    if (shuf && q.length > 1) {
      const candidates = q.map((_, i) => i).filter((i) => i !== idx);
      nextIdx = candidates[Math.floor(Math.random() * candidates.length)];
    } else if (nextIdx >= q.length) {
      if (rep === "all") nextIdx = 0;
      else return;
    }

    setQueueIndex(nextIdx);
    await loadAndStartTrack(q[nextIdx]);
  }, [loadAndStartTrack]);

  const playPrevious = useCallback(async () => {
    const { queue: q, queueIndex: idx, currentTime } = {
      ...latestRef.current,
      currentTime: providerRef.current?.getPlaybackState().currentTime || 0,
    };
    if (currentTime > 4) {
      providerRef.current?.seek(0);
      return;
    }
    if (q.length === 0) return;
    const prevIdx = idx - 1 < 0 ? q.length - 1 : idx - 1;
    setQueueIndex(prevIdx);
    await loadAndStartTrack(q[prevIdx]);
  }, [loadAndStartTrack]);

  useEffect(() => {
    const prov = new HtmlAudioProvider({
      onStateChange: (next) => setPlayback(next),
      onEnded: () => {
        const cur = latestRef.current.currentTrack;
        if (cur) logHistory(cur.id, cur.durationSeconds, true);
        void playNext();
      },
      mediaHandlers: {
        onNext: () => void playNext(),
        onPrevious: () => void playPrevious(),
      },
    });
    providerRef.current = prov;
    return () => {
      prov.dispose();
      providerRef.current = null;
    };
  }, [logHistory, playNext, playPrevious]);

  const playTrack = useCallback(
    async (track: Track, newQueue?: Track[]) => {
      if (newQueue && newQueue.length > 0) {
        const foundIdx = newQueue.findIndex((t) => t.id === track.id);
        setQueue(newQueue);
        setQueueIndex(foundIdx >= 0 ? foundIdx : 0);
      } else {
        setQueue((prev) => {
          const existingIdx = prev.findIndex((t) => t.id === track.id);
          if (existingIdx >= 0) {
            setQueueIndex(existingIdx);
            return prev;
          }
          const next = [...prev, track];
          setQueueIndex(next.length - 1);
          return next;
        });
      }
      await loadAndStartTrack(track);
    },
    [loadAndStartTrack]
  );

  const togglePlay = useCallback(async () => {
    const prov = providerRef.current;
    if (!prov || !latestRef.current.currentTrack) return;
    if (prov.getPlaybackState().status === "playing") {
      prov.pause();
    } else {
      await prov.play();
    }
  }, []);

  const seekTo = useCallback((sec: number) => {
    providerRef.current?.seek(sec);
  }, []);

  const setVolume = useCallback((v: number, muted?: boolean) => {
    providerRef.current?.setVolume(v, muted);
  }, []);

  const toggleRepeat = useCallback(() => {
    setRepeatMode((m) => (m === "off" ? "all" : m === "all" ? "one" : "off"));
  }, []);

  const toggleShuffle = useCallback(() => {
    setShuffle((s) => !s);
  }, []);

  const addToQueue = useCallback((track: Track) => {
    setQueue((prev) => {
      if (prev.some((t) => t.id === track.id)) return prev;
      return [...prev, track];
    });
  }, []);

  const removeFromQueue = useCallback((index: number) => {
    setQueue((prev) => prev.filter((_, i) => i !== index));
    setQueueIndex((cur) => (index < cur ? cur - 1 : cur));
  }, []);

  const reorderQueue = useCallback((fromIdx: number, toIdx: number) => {
    setQueue((prev) => {
      if (
        fromIdx < 0 ||
        toIdx < 0 ||
        fromIdx >= prev.length ||
        toIdx >= prev.length ||
        fromIdx === toIdx
      ) {
        return prev;
      }
      const copy = [...prev];
      const [moved] = copy.splice(fromIdx, 1);
      copy.splice(toIdx, 0, moved);
      return copy;
    });
  }, []);

  const clearQueue = useCallback(() => {
    setQueue((prev) => (latestRef.current.currentTrack ? [latestRef.current.currentTrack] : prev.slice(0, 0)));
    setQueueIndex(latestRef.current.currentTrack ? 0 : -1);
  }, []);

  // Accessible global keyboard shortcuts
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase() || "";
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }
      if (e.code === "Space" && latestRef.current.currentTrack) {
        e.preventDefault();
        void togglePlay();
      } else if (e.code === "ArrowRight" && e.shiftKey) {
        e.preventDefault();
        seekTo((providerRef.current?.getPlaybackState().currentTime || 0) + 10);
      } else if (e.code === "ArrowLeft" && e.shiftKey) {
        e.preventDefault();
        seekTo((providerRef.current?.getPlaybackState().currentTime || 0) - 10);
      } else if (e.key.toLowerCase() === "m" && latestRef.current.currentTrack) {
        const st = providerRef.current?.getPlaybackState();
        if (st) setVolume(st.volume, !st.muted);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [seekTo, setVolume, togglePlay]);

  return (
    <PlayerContext.Provider
      value={{
        currentTrack,
        queue,
        queueIndex,
        playback,
        repeatMode,
        shuffle,
        queueOpen,
        lyricsOpen,
        expandedOpen,
        playTrack,
        togglePlay,
        playNext,
        playPrevious,
        seekTo,
        setVolume,
        toggleRepeat,
        toggleShuffle,
        addToQueue,
        removeFromQueue,
        reorderQueue,
        clearQueue,
        setQueueOpen,
        setLyricsOpen,
        setExpandedOpen,
      }}
    >
      {children}
    </PlayerContext.Provider>
  );
}

export function usePlayer(): PlayerContextValue {
  const ctx = useContext(PlayerContext);
  if (!ctx) throw new Error("usePlayer must be used inside PlayerProvider");
  return ctx;
}
