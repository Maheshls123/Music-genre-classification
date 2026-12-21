"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Compass, Disc3, Home, Library, Search, Settings, User, X } from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Home", icon: Home },
  { href: "/discover", label: "Discover", icon: Compass },
  { href: "/search", label: "Search", icon: Search },
  { href: "/library", label: "Your Library", icon: Library },
  { href: "/profile", label: "Profile", icon: User },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function SidebarNavigation({
  mobileOpen,
  onCloseMobile,
}: {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}) {
  const pathname = usePathname();
  const studioUrl =
    process.env.NEXT_PUBLIC_ACOUSTIC_STUDIO_URL || "http://127.0.0.1:5000";

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 backdrop-blur-xs lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}
      <aside
        aria-label="Primary Sidebar Navigation"
        className={`fixed inset-y-0 left-0 z-50 w-64 shrink-0 border-r border-zinc-200 dark:border-white/10 bg-white/95 dark:bg-zinc-950/95 backdrop-blur-xl p-4 flex flex-col transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-2 pb-5 border-b border-zinc-200 dark:border-white/10">
          <Link href="/" className="flex items-center gap-2.5" onClick={onCloseMobile}>
            <span className="w-9 h-9 rounded-xl bg-gradient-to-br from-rose-500 to-red-600 flex items-center justify-center text-white shadow-md shadow-rose-500/25">
              <Disc3 className="w-5 h-5" />
            </span>
            <div>
              <div className="text-sm font-bold tracking-tight text-zinc-900 dark:text-white">
                SonicPulse
              </div>
              <div className="text-[10px] font-semibold uppercase tracking-widest text-zinc-400">
                AcousticStream
              </div>
            </div>
          </Link>
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-900 dark:hover:text-white lg:hidden"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="mt-5 flex-1 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onCloseMobile}
                className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-rose-500/15 text-rose-500 border border-rose-500/30 font-semibold"
                    : "text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/5 hover:text-zinc-900 dark:hover:text-white"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="pt-4 border-t border-zinc-200 dark:border-white/10 space-y-2">
          <a
            href={studioUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="block rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-900/80 px-3 py-2.5 text-xs text-zinc-600 dark:text-zinc-300 hover:border-rose-500/40 transition"
          >
            <div className="font-semibold text-zinc-900 dark:text-zinc-100">
              AcousticAI Lab Engine
            </div>
            <div className="text-[11px] text-zinc-500 dark:text-zinc-400">
              Open CNN Genre Analyzer &amp; Loudly Studio &rarr;
            </div>
          </a>
        </div>
      </aside>
    </>
  );
}
