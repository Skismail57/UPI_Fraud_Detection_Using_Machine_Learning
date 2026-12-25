/** Shimmer placeholder shown while a lazy-loaded chart chunk downloads. */
export function ChartFallback({ height = 260 }: { height?: number }) {
  return (
    <div
      className="w-full animate-pulse rounded-lg bg-line/[0.06]"
      style={{ height }}
    />
  );
}
