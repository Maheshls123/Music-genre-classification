import { PlaylistEditor } from "@/components/PlaylistEditor";

export default async function PlaylistDetailRoute({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <PlaylistEditor playlistId={id} />;
}
