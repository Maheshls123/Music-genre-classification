import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import {
  addTrackToPlaylist,
  removeTrackFromPlaylist,
  reorderPlaylistTracks,
} from "@/lib/catalog-repo";

export async function POST(
  req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const user = await getSessionUser();
  if (!user) return NextResponse.json({ error: "Authentication required." }, { status: 401 });

  let body: { trackId?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }
  if (!body.trackId) return NextResponse.json({ error: "trackId is required." }, { status: 400 });

  const updated = addTrackToPlaylist(id, body.trackId, user.id);
  if (!updated) return NextResponse.json({ error: "Forbidden or playlist not found." }, { status: 403 });
  return NextResponse.json({ playlist: updated });
}

export async function DELETE(
  req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const user = await getSessionUser();
  if (!user) return NextResponse.json({ error: "Authentication required." }, { status: 401 });

  const { searchParams } = new URL(req.url);
  const trackId = searchParams.get("trackId") || "";
  if (!trackId) return NextResponse.json({ error: "trackId is required." }, { status: 400 });

  const updated = removeTrackFromPlaylist(id, trackId, user.id);
  if (!updated) return NextResponse.json({ error: "Forbidden or playlist not found." }, { status: 403 });
  return NextResponse.json({ playlist: updated });
}

export async function PUT(
  req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const user = await getSessionUser();
  if (!user) return NextResponse.json({ error: "Authentication required." }, { status: 401 });

  let body: { orderedTrackIds?: string[] };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }
  if (!Array.isArray(body.orderedTrackIds)) {
    return NextResponse.json({ error: "orderedTrackIds array required." }, { status: 400 });
  }

  const updated = reorderPlaylistTracks(id, body.orderedTrackIds, user.id);
  if (!updated) return NextResponse.json({ error: "Forbidden or playlist not found." }, { status: 403 });
  return NextResponse.json({ playlist: updated });
}
