import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { getArtistDetail } from "@/lib/catalog-repo";

export async function GET(
  _req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const user = await getSessionUser();
  const detail = getArtistDetail(id, user?.id || null);
  if (!detail) {
    return NextResponse.json({ error: "Artist not found." }, { status: 404 });
  }
  return NextResponse.json(detail);
}
