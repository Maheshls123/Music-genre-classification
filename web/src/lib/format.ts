export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds || 0));
  const mins = Math.floor(s / 60);
  const secs = s % 60;
  return `${mins}:${secs < 10 ? "0" : ""}${secs}`;
}

const SWATCHES = [
  "from-rose-600/80 via-red-700/70 to-zinc-900",
  "from-indigo-600/80 via-violet-700/70 to-zinc-900",
  "from-emerald-600/80 via-teal-700/70 to-zinc-900",
  "from-amber-600/80 via-orange-700/70 to-zinc-900",
  "from-cyan-600/80 via-sky-700/70 to-zinc-900",
];

export function artworkGradient(seed: string): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return SWATCHES[hash % SWATCHES.length];
}
