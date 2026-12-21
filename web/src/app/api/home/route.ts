import { NextResponse } from "next/server";
import { getSessionUser } from "@/lib/auth";
import {
  getRecommendations,
  listAlbums,
  listArtists,
  listGenres,
  listListeningHistory,
  listPlaylists,
  listTracks,
} from "@/lib/catalog-repo";

export async function GET(req: Request) {
  const user = await getSessionUser();
  const uid = user?.id || null;
  const { searchParams } = new URL(req.url);
  const genreId = (searchParams.get("genreId") || "").trim() || undefined;
  const limit = Math.max(8, Math.min(100, Number(searchParams.get("limit") || 48)));

  const tracks = listTracks({ genreId, limit }, uid);
  const albums = listAlbums({ limit: 16 });
  const artists = listArtists().slice(0, 16);
  const genres = listGenres();
  const playlists = listPlaylists(uid);
  const recentlyPlayed = listListeningHistory(uid, 10);
  const recommendations = getRecommendations(uid);

  return NextResponse.json({
    user,
    recentlyPlayed,
    recommendations,
    tracks,
    albums,
    artists,
    genres,
    playlists,
  });
}
