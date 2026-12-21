import { AlbumPage } from "@/components/AlbumPage";

export default async function AlbumDetailRoute({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <AlbumPage albumId={id} />;
}
