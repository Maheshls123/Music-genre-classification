import { NextResponse } from "next/server";
import crypto from "node:crypto";
import { getDb } from "@/lib/db";
import { hashPassword, SESSION_COOKIE_NAME, signSessionToken } from "@/lib/auth";
import { checkRateLimit } from "@/lib/rate-limit";

export async function POST(req: Request) {
  const ip = req.headers.get("x-forwarded-for") || "local";
  if (!checkRateLimit(`signup:${ip}`, 15, 60_000).allowed) {
    return NextResponse.json({ error: "Too many sign-up attempts. Try again shortly." }, { status: 429 });
  }

  let body: { email?: string; username?: string; displayName?: string; password?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON payload." }, { status: 400 });
  }

  const email = (body.email || "").trim().toLowerCase();
  const username = (body.username || "").trim().toLowerCase().replace(/[^a-z0-9_.-]/g, "");
  const displayName = (body.displayName || username || "Listener").trim();
  const password = body.password || "";

  if (!email.includes("@") || email.length < 5) {
    return NextResponse.json({ error: "Valid email address is required." }, { status: 400 });
  }
  if (username.length < 3) {
    return NextResponse.json({ error: "Username must be at least 3 alphanumeric characters." }, { status: 400 });
  }
  if (password.length < 6) {
    return NextResponse.json({ error: "Password must be at least 6 characters." }, { status: 400 });
  }

  const db = getDb();
  const dup = db
    .prepare("SELECT id FROM users WHERE LOWER(email) = ? OR LOWER(username) = ? LIMIT 1")
    .get(email, username);
  if (dup) {
    return NextResponse.json({ error: "An account with that email or username already exists." }, { status: 409 });
  }

  const id = `usr_${crypto.randomBytes(8).toString("hex")}`;
  const pwHash = hashPassword(password);
  db.prepare(
    "INSERT INTO users (id, email, username, display_name, password_hash, role) VALUES (?, ?, ?, ?, ?, 'listener')"
  ).run(id, email, username, displayName, pwHash);
  db.prepare("INSERT OR IGNORE INTO user_preferences (user_id) VALUES (?)").run(id);

  const token = signSessionToken(id);
  const res = NextResponse.json(
    {
      user: { id, email, username, displayName, avatarUrl: "", role: "listener" },
    },
    { status: 201 }
  );
  res.cookies.set(SESSION_COOKIE_NAME, token, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 24 * 7,
  });
  return res;
}
