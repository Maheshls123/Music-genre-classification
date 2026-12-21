import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { getAlbumDetail } from "@/lib/catalog-repo";

export async function GET(
  _req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const user = await getSessionUser();
  const detail = getAlbumDetail(id, user?.id || null);
  if (!detail) {
    return NextResponse.json({ error: "Album not found." }, { status: 404 });
  }
  return NextResponse.json(detail);
}
