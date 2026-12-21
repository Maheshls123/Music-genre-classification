import { ArtistPage } from "@/components/ArtistPage";

export default async function ArtistDetailRoute({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <ArtistPage artistId={id} />;
}
