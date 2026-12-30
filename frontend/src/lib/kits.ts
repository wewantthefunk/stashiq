import type { StockHolding } from "../api/types";

/**
 * Choose which storage bins supply `quantity` units: the preferred bin first,
 * then whichever bins hold the most.
 */
export function allocate(bins: StockHolding[], quantity: number, preferredBinId = "") {
  const ordered = [...bins].sort(
    (a, b) =>
      Number(b.bin_id === preferredBinId) - Number(a.bin_id === preferredBinId) ||
      b.quantity - a.quantity,
  );
  const sources: StockHolding[] = [];
  let remaining = quantity;
  for (const bin of ordered) {
    if (remaining <= 0) break;
    const take = Math.min(remaining, bin.quantity);
    if (take <= 0) continue;
    sources.push({ ...bin, quantity: take });
    remaining -= take;
  }
  return { sources, short: Math.max(0, remaining) };
}
