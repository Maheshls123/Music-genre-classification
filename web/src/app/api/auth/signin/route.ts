import { NextResponse } from "next/server";
import { getDb } from "@/lib/db";
import { SESSION_COOKIE_NAME, signSessionToken, verifyPassword } from "@/lib/auth";
import { checkRateLimit } from "@/lib/rate-limit";

export async function POST(req: Request) {
  const ip = req.headers.get("x-forwarded-for") || "local";
  if (!checkRateLimit(`signin:${ip}`, 25, 60_000).allowed) {
    return NextResponse.json({ error: "Too many sign-in attempts. Please wait a minute." }, { status: 429 });
  }

  let body: { email?: string; password?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON payload." }, { status: 400 });
  }

  const identifier = (body.email || "").trim().toLowerCase();
  const password = body.password || "";
  if (!identifier || !password) {
    return NextResponse.json({ error: "Email/username and password are required." }, { status: 400 });
  }

  const db = getDb();
  const user = db
    .prepare(
      "SELECT id, email, username, display_name, avatar_url, password_hash, role FROM users WHERE LOWER(email) = ? OR LOWER(username) = ? LIMIT 1"
    )
    .get(identifier, identifier) as
    | {
        id: string;
        email: string;
        username: string;
        display_name: string;
        avatar_url: string;
        password_hash: string;
        role: "listener" | "creator" | "admin";
      }
    | undefined;

  if (!user || !verifyPassword(password, user.password_hash)) {
    return NextResponse.json({ error: "Invalid credentials." }, { status: 401 });
  }

  const token = signSessionToken(user.id);
  const res = NextResponse.json({
    user: {
      id: user.id,
      email: user.email,
      username: user.username,
      displayName: user.display_name,
      avatarUrl: user.avatar_url,
      role: user.role,
    },
  });
  res.cookies.set(SESSION_COOKIE_NAME, token, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 24 * 7,
  });
  return res;
}
