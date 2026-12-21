"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import type { SearchResultsPayload } from "@/types/music";

export function SearchBar() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [suggestions, setSuggestions] = useState<SearchResultsPayload | null>(null);
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState<string[]>([]);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem("sonicpulse_search_history") || "[]");
      if (Array.isArray(saved)) setHistory(saved.slice(0, 6));
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setSuggestions(null);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`/api/search?q=${encodeURIComponent(trimmed)}`);
        if (res.ok) {
          setSuggestions((await res.json()) as SearchResultsPayload);
        }
      } catch {
        setSuggestions(null);
      }
    }, 260);
    return () => clearTimeout(timer);
  }, [query]);

  function submitSearch(term: string) {
    const clean = term.trim();
    if (!clean) return;
    setOpen(false);
    const nextHist = [clean, ...history.filter((h) => h !== clean)].slice(0, 6);
    setHistory(nextHist);
    try {
      localStorage.setItem("sonicpulse_search_history", JSON.stringify(nextHist));
    } catch {
      // ignore
    }
    router.push(`/search?q=${encodeURIComponent(clean)}`);
  }

  return (
    <div ref={containerRef} className="relative w-full max-w-md">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submitSearch(query);
        }}
        role="search"
        className="flex items-center gap-2 rounded-full border border-zinc-200 dark:border-white/10 bg-zinc-100/80 dark:bg-zinc-900/90 px-3.5 py-1.5 focus-within:border-rose-500/60"
      >
        <Search className="w-4 h-4 text-zinc-400 shrink-0" />
        <input
          type="search"
          aria-label="Search songs, artists, albums, genres, or playlists"
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          placeholder="Search songs, artists, albums, genres..."
          className="w-full bg-transparent text-sm text-zinc-900 dark:text-zinc-100 placeholder:text-zinc-400 focus:outline-none"
        />
        {query && (
          <button
            type="button"
            onClick={() => {
              setQuery("");
              setSuggestions(null);
            }}
            aria-label="Clear search"
            className="text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </form>

      {open && (suggestions || (!query.trim() && history.length > 0)) && (
        <div className="absolute left-0 right-0 top-full mt-1.5 z-50 rounded-2xl border border-zinc-200 dark:border-white/15 bg-white dark:bg-zinc-900 p-2 shadow-2xl">
          {!query.trim() && history.length > 0 && (
            <div>
              <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                Recent Searches
              </div>
              {history.map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => {
                    setQuery(item);
                    submitSearch(item);
                  }}
                  className="w-full text-left px-2.5 py-1.5 rounded-lg text-xs text-zinc-700 dark:text-zinc-200 hover:bg-rose-500/10"
                >
                  {item}
                </button>
              ))}
            </div>
          )}

          {suggestions && (
            <div className="space-y-1 max-h-72 overflow-y-auto">
              {suggestions.tracks.slice(0, 4).map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => submitSearch(t.title)}
                  className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs text-zinc-800 dark:text-zinc-100 hover:bg-rose-500/10"
                >
                  <span className="truncate font-medium">{t.title}</span>
                  <span className="text-[10px] text-zinc-400 ml-2 shrink-0">Track</span>
                </button>
              ))}
              {suggestions.artists.slice(0, 3).map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    router.push(`/artists/${a.id}`);
                  }}
                  className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs text-zinc-800 dark:text-zinc-100 hover:bg-rose-500/10"
                >
                  <span className="truncate font-medium">{a.name}</span>
                  <span className="text-[10px] text-zinc-400 ml-2 shrink-0">Artist</span>
                </button>
              ))}
              {suggestions.tracks.length === 0 &&
                suggestions.artists.length === 0 &&
                suggestions.albums.length === 0 && (
                  <p className="px-2.5 py-2 text-xs text-zinc-400">
                    Press Enter to search full catalog.
                  </p>
                )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
