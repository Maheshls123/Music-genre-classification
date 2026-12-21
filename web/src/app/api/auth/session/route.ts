import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import { getUserPreferences } from "@/lib/catalog-repo";

export async function GET() {
  const user = await getSessionUser();
  if (!user) {
    return NextResponse.json({ user: null, preferences: null });
  }
  const preferences = getUserPreferences(user.id);
  return NextResponse.json({ user, preferences });
}
