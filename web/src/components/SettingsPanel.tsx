"use client";

import React, { useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import type { AudioQuality, ThemeMode } from "@/types/music";

export function SettingsPanel() {
  const { user, preferences, refreshSession } = useAuth();
  const { theme, setTheme } = useTheme();
  const [quality, setQuality] = useState<AudioQuality>("high");
  const [autoplay, setAutoplay] = useState(true);
  const [crossfade, setCrossfade] = useState(0);
  const [reducedMotion, setReducedMotion] = useState(false);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  useEffect(() => {
    if (preferences) {
      setQuality(preferences.audioQuality);
      setAutoplay(preferences.autoplayNext);
      setCrossfade(preferences.crossfadeSeconds);
      setReducedMotion(preferences.reducedMotion);
    }
  }, [preferences]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSavedNotice(null);
    if (!user) {
      setSavedNotice("Theme saved locally. Sign in to sync account preferences.");
      return;
    }
    const res = await fetch("/api/preferences", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        theme,
        audioQuality: quality,
        autoplayNext: autoplay,
        crossfadeSeconds: crossfade,
        reducedMotion,
      }),
    });
    if (res.ok) {
      await refreshSession();
      setSavedNotice("Preferences saved.");
    } else {
      setSavedNotice("Could not save preferences.");
    }
  }

  return (
    <form
      onSubmit={(e) => void handleSave(e)}
      className="max-w-xl rounded-3xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-6 space-y-5"
    >
      <div>
        <h1 className="text-xl font-bold">Playback &amp; Interface Settings</h1>
        <p className="text-xs text-zinc-500">
          Configure appearance, audio quality, and accessibility preferences.
        </p>
      </div>

      <label className="block space-y-1.5 text-sm">
        <span className="font-medium">Color Theme</span>
        <select
          value={theme}
          onChange={(e) => setTheme(e.target.value as ThemeMode)}
          className="w-full rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-sm"
        >
          <option value="dark">Dark Studio</option>
          <option value="light">Light Editorial</option>
          <option value="system">System Default</option>
        </select>
      </label>

      <label className="block space-y-1.5 text-sm">
        <span className="font-medium">Preferred Streaming Quality</span>
        <select
          value={quality}
          onChange={(e) => setQuality(e.target.value as AudioQuality)}
          className="w-full rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-sm"
        >
          <option value="standard">Standard (128 kbps)</option>
          <option value="high">High (320 kbps AAC / MP3)</option>
          <option value="lossless">Lossless Studio WAV (where available)</option>
        </select>
      </label>

      <label className="block space-y-1.5 text-sm">
        <span className="font-medium">Crossfade ({crossfade}s)</span>
        <input
          type="range"
          min={0}
          max={12}
          value={crossfade}
          onChange={(e) => setCrossfade(Number(e.target.value))}
          className="w-full accent-rose-500"
        />
      </label>

      <label className="flex items-center gap-2.5 text-sm cursor-pointer">
        <input
          type="checkbox"
          checked={autoplay}
          onChange={(e) => setAutoplay(e.target.checked)}
          className="accent-rose-500 w-4 h-4"
        />
        <span>Autoplay next track in queue</span>
      </label>

      <label className="flex items-center gap-2.5 text-sm cursor-pointer">
        <input
          type="checkbox"
          checked={reducedMotion}
          onChange={(e) => setReducedMotion(e.target.checked)}
          className="accent-rose-500 w-4 h-4"
        />
        <span>Prefer reduced motion animations</span>
      </label>

      <button
        type="submit"
        className="rounded-full bg-rose-500 hover:bg-rose-600 px-5 py-2 text-sm font-semibold text-white"
      >
        Save Preferences
      </button>
      {savedNotice && <p className="text-xs text-emerald-400">{savedNotice}</p>}
    </form>
  );
}
