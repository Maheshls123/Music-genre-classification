"use client";

import React, { useState } from "react";
import { SidebarNavigation } from "./SidebarNavigation";
import { TopNavigation } from "./TopNavigation";
import { MusicPlayer } from "./MusicPlayer";
import { PlaybackQueue } from "./PlaybackQueue";
import { LyricsPanel } from "./LyricsPanel";

export function ApplicationShell({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="min-h-screen bg-zinc-50 dark:bg-zinc-950 text-zinc-900 dark:text-zinc-100 flex">
      <SidebarNavigation
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex-1 flex flex-col min-w-0">
        <TopNavigation onOpenMobileMenu={() => setMobileOpen(true)} />
        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 pb-28 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
      <PlaybackQueue />
      <LyricsPanel />
      <MusicPlayer />
    </div>
  );
}
