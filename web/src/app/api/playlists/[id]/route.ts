import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { deletePlaylist, getPlaylistDetail, updatePlaylist } from "@/lib/catalog-repo";

export async function GET(
  _req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const user = await getSessionUser();
  const detail = getPlaylistDetail(id, user?.id || null);
  if (!detail) {
    return NextResponse.json({ error: "Playlist not found or private." }, { status: 404 });
  }
  return NextResponse.json({ playlist: detail });
}

export async function PATCH(
  req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  }
  let body: { title?: string; description?: string; artworkUrl?: string; isPublic?: boolean };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }
  const updated = updatePlaylist(id, user.id, body);
  if (!updated) {
    return NextResponse.json({ error: "Playlist not found or forbidden." }, { status: 403 });
  }
  return NextResponse.json({ playlist: updated });
}

export async function DELETE(
  _req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  }
  const ok = deletePlaylist(id, user.id);
  if (!ok) {
    return NextResponse.json({ error: "Playlist not found or forbidden." }, { status: 403 });
  }
  return NextResponse.json({ success: true });
}
