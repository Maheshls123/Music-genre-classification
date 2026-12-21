import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { searchCatalog } from "@/lib/catalog-repo";

export async function GET(req: Request) {
  const { searchParams } = new URL(req.url);
  const q = (searchParams.get("q") || "").trim();
  const user = await getSessionUser();
  const results = searchCatalog(q, user?.id || null);
  return NextResponse.json(results);
}
