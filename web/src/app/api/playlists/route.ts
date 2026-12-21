import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { createPlaylist, listPlaylists } from "@/lib/catalog-repo";

export async function GET() {
  const user = await getSessionUser();
  const playlists = listPlaylists(user?.id || null);
  return NextResponse.json({ playlists });
}

export async function POST(req: Request) {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Sign in to create playlists." }, { status: 401 });
  }
  let body: { title?: string; description?: string; artworkUrl?: string; isPublic?: boolean };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }
  if (!body.title || body.title.trim().length < 2) {
    return NextResponse.json({ error: "Playlist title must be at least 2 characters." }, { status: 400 });
  }
  const playlist = createPlaylist(user.id, {
    title: body.title,
    description: body.description,
    artworkUrl: body.artworkUrl,
    isPublic: body.isPublic,
  });
  return NextResponse.json({ playlist }, { status: 201 });
}
