"use client";

import React from "react";
import Link from "next/link";
import { Menu, Moon, Sun, User as UserIcon } from "lucide-react";
import { useTheme } from "@/context/ThemeContext";
import { useAuth } from "@/context/AuthContext";
import { SearchBar } from "./SearchBar";

export function TopNavigation({ onOpenMobileMenu }: { onOpenMobileMenu: () => void }) {
  const { resolvedTheme, toggleTheme } = useTheme();
  const { user, signOut } = useAuth();

  return (
    <header className="sticky top-0 z-30 border-b border-zinc-200 dark:border-white/10 bg-white/85 dark:bg-zinc-950/85 backdrop-blur-xl px-4 py-3 flex items-center justify-between gap-3">
      <div className="flex items-center gap-3 flex-1 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open menu"
          className="p-2 rounded-xl border border-zinc-200 dark:border-white/10 text-zinc-700 dark:text-zinc-200 lg:hidden"
        >
          <Menu className="w-4 h-4" />
        </button>
        <SearchBar />
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={`Switch to ${resolvedTheme === "dark" ? "light" : "dark"} theme`}
          className="p-2 rounded-full border border-zinc-200 dark:border-white/10 text-zinc-600 dark:text-zinc-300 hover:text-zinc-900 dark:hover:text-white"
        >
          {resolvedTheme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>

        {user ? (
          <div className="flex items-center gap-2">
            <Link
              href="/profile"
              className="inline-flex items-center gap-2 rounded-full border border-zinc-200 dark:border-white/10 px-3 py-1.5 text-xs font-semibold text-zinc-800 dark:text-zinc-100 hover:border-rose-500/40"
            >
              <UserIcon className="w-3.5 h-3.5 text-rose-500" />
              <span className="hidden sm:inline">{user.displayName}</span>
            </Link>
            <button
              type="button"
              onClick={() => void signOut()}
              className="text-xs font-medium text-zinc-500 hover:text-rose-500 px-2 py-1"
            >
              Sign out
            </button>
          </div>
        ) : (
          <Link
            href="/auth"
            className="inline-flex items-center rounded-full bg-rose-500 hover:bg-rose-600 px-3.5 py-1.5 text-xs font-semibold text-white transition"
          >
            Sign in
          </Link>
        )}
      </div>
    </header>
  );
}
