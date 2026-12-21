"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";

export default function AuthRoute() {
  const router = useRouter();
  const { refreshSession } = useAuth();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const url = mode === "signin" ? "/api/auth/signin" : "/api/auth/signup";
      const payload =
        mode === "signin"
          ? { email, password }
          : { email, username, displayName, password };
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = (await res.json()) as { error?: string };
      if (!res.ok) throw new Error(data.error || "Authentication failed.");
      await refreshSession();
      router.push("/library");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication error.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-md mx-auto rounded-3xl border border-zinc-200 dark:border-white/10 bg-white/85 dark:bg-zinc-900/70 p-6 sm:p-8 space-y-5 shadow-xl">
      <div className="flex rounded-full bg-zinc-200/70 dark:bg-white/5 p-1 text-xs font-semibold">
        <button
          type="button"
          onClick={() => setMode("signin")}
          className={`flex-1 rounded-full py-2 ${mode === "signin" ? "bg-rose-500 text-white" : "text-zinc-500"}`}
        >
          Sign In
        </button>
        <button
          type="button"
          onClick={() => setMode("signup")}
          className={`flex-1 rounded-full py-2 ${mode === "signup" ? "bg-rose-500 text-white" : "text-zinc-500"}`}
        >
          Create Account
        </button>
      </div>

      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3.5">
        <input
          type="text"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder={mode === "signin" ? "Email or username" : "Email address"}
          className="w-full rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3.5 py-2.5 text-sm"
        />
        {mode === "signup" && (
          <>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Username (e.g. maya_beats)"
              className="w-full rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3.5 py-2.5 text-sm"
            />
            <input
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Display Name (optional)"
              className="w-full rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3.5 py-2.5 text-sm"
            />
          </>
        )}
        <input
          type="password"
          required
          minLength={6}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Password (min 6 chars)"
          className="w-full rounded-xl border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-3.5 py-2.5 text-sm"
        />

        {error && (
          <p className="text-xs text-rose-400" role="alert">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-full bg-rose-500 hover:bg-rose-600 disabled:opacity-50 py-2.5 text-sm font-semibold text-white transition"
        >
          {busy ? "Please wait..." : mode === "signin" ? "Sign In" : "Create Account"}
        </button>
      </form>

      {mode === "signin" && (
        <div className="pt-2 border-t border-zinc-200 dark:border-white/10 text-xs text-zinc-500 flex items-center justify-between">
          <span>Demo listener: demo@sonicpulse.local</span>
          <button
            type="button"
            onClick={() => {
              setEmail("demo@sonicpulse.local");
              setPassword("DemoPass!2026");
            }}
            className="text-rose-500 font-semibold hover:underline"
          >
            Fill Demo
          </button>
        </div>
      )}
    </div>
  );
}
