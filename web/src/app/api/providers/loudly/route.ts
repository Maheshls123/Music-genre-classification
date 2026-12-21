import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { upsertLoudlyGeneratedTrack } from "@/lib/catalog-repo";

const BACKEND_ORIGIN = process.env.ACOUSTIC_BACKEND_URL || "http://127.0.0.1:5000";

export async function GET(req: Request) {
  const { searchParams } = new URL(req.url);
  const shouldSync = searchParams.get("sync") === "1";
  const envConfigured = Boolean((process.env.LOUDLY_API_KEY || "").trim());
  let backendConfigured = false;
  let syncedCount = 0;

  try {
    const r = await fetch(`${BACKEND_ORIGIN}/api/loudly/status`, { cache: "no-store" });
    if (r.ok) {
      const d = (await r.json()) as { configured?: boolean };
      backendConfigured = Boolean(d.configured);
    }
  } catch {
    backendConfigured = false;
  }

  const configured = envConfigured || backendConfigured;

  if (shouldSync && configured) {
    try {
      const r = await fetch(`${BACKEND_ORIGIN}/api/songs/search?q=&limit=30`, { cache: "no-store" });
      if (r.ok) {
        const d = (await r.json()) as {
          results?: Array<{
            id?: string;
            title?: string;
            genre?: string;
            bpm?: number;
            duration?: number;
            local_audio_url?: string;
            preview_url?: string;
            artwork_url?: string;
            reason?: string;
          }>;
        };
        for (const item of d.results || []) {
          const streamUrl = item.local_audio_url || item.preview_url || "";
          if (!streamUrl) continue;
          upsertLoudlyGeneratedTrack({
            id: item.id,
            title: item.title || "Loudly Track",
            genre: item.genre,
            bpm: item.bpm,
            duration: item.duration,
            streamUrl,
            artworkUrl: item.artwork_url,
            prompt: item.reason || item.genre || "Loudly Music API Catalog",
          });
          syncedCount += 1;
        }
      }
    } catch {
      // ignore sync errors when backend offline
    }
  }

  return NextResponse.json({
    configured,
    source: envConfigured ? "nextjs_env" : backendConfigured ? "acoustic_backend" : "none",
    syncedCount,
  });
}

export async function POST(req: Request) {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json(
      { error: "Please sign in before generating or importing licensed Loudly tracks." },
      { status: 401 }
    );
  }

  let body: { prompt?: string; genre?: string; duration?: number };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }

  const prompt = (body.prompt || "").trim();
  if (!prompt) {
    return NextResponse.json({ error: "Prompt is required to generate an authorized Loudly track." }, { status: 400 });
  }

  // Prefer server-side Loudly call when LOUDLY_API_KEY is configured in Next.js, otherwise proxy safely through Flask backend
  const key = (process.env.LOUDLY_API_KEY || "").trim();
  if (key) {
    const form = new FormData();
    form.append("prompt", prompt);
    form.append("duration", String(Math.max(30, Math.min(180, Number(body.duration || 120)))));
    const base = (process.env.LOUDLY_API_BASE || "https://soundtracks.loudly.com").replace(/\/$/, "");
    const resp = await fetch(`${base}/api/ai/prompt/songs`, {
      method: "POST",
      headers: { "API-KEY": key, Accept: "application/json" },
      body: form,
    });
    if (!resp.ok) {
      return NextResponse.json(
        { error: `Loudly API responded HTTP ${resp.status}. Verify API key and plan limits.` },
        { status: 400 }
      );
    }
    const data = (await resp.json()) as {
      id?: string;
      title?: string;
      bpm?: number;
      duration?: number;
      music_file_path?: string;
      cover_image_path?: string;
    };
    if (!data.music_file_path) {
      return NextResponse.json({ error: "Loudly response missing authorized stream URL." }, { status: 502 });
    }
    const track = upsertLoudlyGeneratedTrack({
      id: data.id,
      title: data.title || prompt.slice(0, 48),
      genre: body.genre,
      bpm: data.bpm,
      duration: data.duration,
      streamUrl: data.music_file_path,
      artworkUrl: data.cover_image_path,
      prompt,
    });
    return NextResponse.json({ track }, { status: 201 });
  }

  try {
    const r = await fetch(`${BACKEND_ORIGIN}/api/loudly/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, genre: body.genre || "", duration: body.duration || 120 }),
    });
    const d = (await r.json()) as {
      success?: boolean;
      error?: string;
      track?: {
        id?: string;
        title?: string;
        genre?: string;
        bpm?: number;
        duration?: number;
        local_audio_url?: string;
        artwork_url?: string;
      };
    };
    if (!r.ok || !d.success || !d.track?.local_audio_url) {
      return NextResponse.json({ error: d.error || "Loudly provider is not configured on backend." }, { status: 400 });
    }
    const track = upsertLoudlyGeneratedTrack({
      id: d.track.id,
      title: d.track.title || prompt.slice(0, 48),
      genre: d.track.genre,
      bpm: d.track.bpm,
      duration: d.track.duration,
      streamUrl: d.track.local_audio_url,
      artworkUrl: d.track.artwork_url,
      prompt,
    });
    return NextResponse.json({ track }, { status: 201 });
  } catch {
    return NextResponse.json(
      { error: "No LOUDLY_API_KEY configured in server environment and AcousticAI backend unavailable." },
      { status: 503 }
    );
  }
}
