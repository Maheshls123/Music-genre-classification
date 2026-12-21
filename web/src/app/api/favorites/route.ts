import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { listFavorites, toggleFavorite } from "@/lib/catalog-repo";

export async function GET() {
  const user = await getSessionUser();
  if (!user) return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  return NextResponse.json({ favorites: listFavorites(user.id) });
}

export async function POST(req: Request) {
  const user = await getSessionUser();
  if (!user) return NextResponse.json({ error: "Sign in to favorite songs." }, { status: 401 });
  let body: { trackId?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }
  if (!body.trackId) return NextResponse.json({ error: "trackId is required." }, { status: 400 });
  return NextResponse.json(toggleFavorite(user.id, body.trackId));
}
