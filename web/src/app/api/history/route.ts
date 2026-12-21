import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { listListeningHistory, recordListeningEvent } from "@/lib/catalog-repo";

export async function GET() {
  const user = await getSessionUser();
  return NextResponse.json({ history: listListeningHistory(user?.id || null, 25) });
}

export async function POST(req: Request) {
  const user = await getSessionUser();
  let body: { trackId?: string; progressSeconds?: number; completed?: boolean };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }
  if (!body.trackId) {
    return NextResponse.json({ error: "trackId is required." }, { status: 400 });
  }
  recordListeningEvent(
    user?.id || null,
    body.trackId,
    Number(body.progressSeconds || 0),
    Boolean(body.completed)
  );
  return NextResponse.json({ success: true });
}
