import type { BinContent } from "../api/types";

/** Highest quantity first; equal quantities are A–Z by item name. */
export function sortBinContents<T extends { quantity: number; item: { name: string } }>(
  rows: T[],
): T[] {
  return [...rows].sort(
    (a, b) =>
      b.quantity - a.quantity ||
      a.item.name.localeCompare(b.item.name, undefined, { sensitivity: "base" }),
  );
}

/** Replace or add one line, then sort by the bin-list rules. */
export function withUpdatedBinContent(contents: BinContent[], updated: BinContent): BinContent[] {
  const exists = contents.some((row) => row.item.id === updated.item.id);
  const next = exists
    ? contents.map((row) => (row.item.id === updated.item.id ? updated : row))
    : [...contents, updated];
  return sortBinContents(next);
}
