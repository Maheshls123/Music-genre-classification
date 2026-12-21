import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { listUserLibrary, toggleLibraryItem } from "@/lib/catalog-repo";

export async function GET() {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Sign in to view your library." }, { status: 401 });
  }
  return NextResponse.json(listUserLibrary(user.id));
}

export async function POST(req: Request) {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ error: "Sign in to save items to your library." }, { status: 401 });
  }
  let body: { entityType?: "album" | "artist" | "playlist"; entityId?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }
  if (!body.entityType || !body.entityId || !["album", "artist", "playlist"].includes(body.entityType)) {
    return NextResponse.json({ error: "Valid entityType and entityId are required." }, { status: 400 });
  }
  return NextResponse.json(toggleLibraryItem(user.id, body.entityType, body.entityId));
}
