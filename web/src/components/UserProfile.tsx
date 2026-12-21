"use client";

import React from "react";
import Link from "next/link";
import { Shield, User as UserIcon } from "lucide-react";
import { useAuth } from "@/context/AuthContext";

export function UserProfile() {
  const { user, loading, signOut } = useAuth();

  if (loading) {
    return <div className="p-8 text-sm text-zinc-400">Loading profile...</div>;
  }

  if (!user) {
    return (
      <div className="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-8 text-center space-y-3">
        <h1 className="text-xl font-bold">Guest Listener Session</h1>
        <p className="text-sm text-zinc-500 max-w-md mx-auto">
          You are currently browsing as a guest. Sign in to create playlists, save favorites, and persist listening preferences.
        </p>
        <Link
          href="/auth"
          className="inline-flex rounded-full bg-rose-500 hover:bg-rose-600 px-5 py-2 text-sm font-semibold text-white"
        >
          Sign in / Sign up
        </Link>
      </div>
    );
  }

  return (
    <div className="max-w-xl rounded-3xl border border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-900/60 p-6 space-y-5">
      <div className="flex items-center gap-4">
        <div className="w-16 h-16 rounded-full bg-rose-500/15 border border-rose-500/30 flex items-center justify-center text-rose-500">
          <UserIcon className="w-8 h-8" />
        </div>
        <div>
          <h1 className="text-xl font-bold">{user.displayName}</h1>
          <p className="text-xs text-zinc-500">
            @{user.username} &bull; {user.email}
          </p>
        </div>
      </div>
      <div className="flex items-center gap-2 text-xs text-zinc-400">
        <Shield className="w-4 h-4 text-emerald-400" />
        <span>Role: {user.role} &bull; HttpOnly HMAC-SHA256 session active</span>
      </div>
      <div className="flex gap-3">
        <Link
          href="/settings"
          className="rounded-full border border-zinc-300 dark:border-white/15 px-4 py-2 text-xs font-semibold"
        >
          Account Preferences
        </Link>
        <button
          type="button"
          onClick={() => void signOut()}
          className="rounded-full bg-rose-500 hover:bg-rose-600 px-4 py-2 text-xs font-semibold text-white"
        >
          Sign out
        </button>
      </div>
    </div>
  );
}
