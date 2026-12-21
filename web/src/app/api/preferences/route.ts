import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { getUserPreferences, saveUserPreferences } from "@/lib/catalog-repo";
import type { UserPreferences } from "@/types/music";

export async function GET() {
  const user = await getSessionUser();
  if (!user) return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  return NextResponse.json({ preferences: getUserPreferences(user.id) });
}

export async function PATCH(req: Request) {
  const user = await getSessionUser();
  if (!user) return NextResponse.json({ error: "Sign in to save preferences." }, { status: 401 });
  let body: Partial<Omit<UserPreferences, "userId">>;
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }
  return NextResponse.json({ preferences: saveUserPreferences(user.id, body) });
}
