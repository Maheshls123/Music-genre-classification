import { SearchResults } from "@/components/SearchResults";

export default async function SearchRoute({
  searchParams,
}: {
  searchParams: Promise<{ q?: string }>;
}) {
  const { q } = await searchParams;
  return <SearchResults initialQuery={q || ""} />;
}
