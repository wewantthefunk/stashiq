import { describe, expect, it } from "vitest";

import type { BinContent } from "../api/types";
import { sortBinContents, withUpdatedBinContent } from "./binContents";

const row = (name: string, quantity: number) => ({ item: { name }, quantity });

const content = (id: string, name: string, quantity: number): BinContent => ({
  item: { id, name, category: "gear", sku: null },
  quantity,
  updated_at: "2027-01-01T00:00:00",
});

describe("sortBinContents", () => {
  it("sorts by quantity highest to lowest", () => {
    const sorted = sortBinContents([row("Cones", 2), row("Balls", 10), row("Bibs", 5)]);
    expect(sorted.map((r) => r.item.name)).toEqual(["Balls", "Bibs", "Cones"]);
  });

  it("sorts equal quantities by name A-Z", () => {
    const sorted = sortBinContents([row("cones", 4), row("Balls", 4), row("bibs", 4)]);
    expect(sorted.map((r) => r.item.name)).toEqual(["Balls", "bibs", "cones"]);
  });
});

describe("withUpdatedBinContent", () => {
  it("re-sorts after a quantity change", () => {
    const next = withUpdatedBinContent(
      [content("1", "Balls", 10), content("2", "Cones", 3)],
      content("2", "Cones", 12),
    );
    expect(next.map((r) => [r.item.name, r.quantity])).toEqual([
      ["Cones", 12],
      ["Balls", 10],
    ]);
  });
});
