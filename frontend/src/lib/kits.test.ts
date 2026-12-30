import { describe, expect, it } from "vitest";

import { allocate } from "./kits";

const bin = (bin_id: string, quantity: number) => ({ bin_id, bin_name: bin_id, quantity });
const bins = [bin("A", 3), bin("B", 10)];

describe("allocate", () => {
  it("takes from the fullest bin by default", () => {
    expect(allocate(bins, 4)).toEqual({ sources: [bin("B", 4)], short: 0 });
  });

  it("uses the preferred bin first and splits the rest", () => {
    expect(allocate(bins, 5, "A")).toEqual({ sources: [bin("A", 3), bin("B", 2)], short: 0 });
  });

  it("reports shortages", () => {
    expect(allocate(bins, 15).short).toBe(2);
    expect(allocate([], 2)).toEqual({ sources: [], short: 2 });
  });
});
