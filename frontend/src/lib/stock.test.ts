import { describe, expect, it } from "vitest";

import type { StockLevel } from "../api/types";
import { guessReceiveAction, parseQty, sortLevels, writeOffActions } from "./stock";

const actions = [
  { id: "CHECKIN", name: "Checkin equipment" },
  { id: "CHECKOUT", name: "Checkout equipment" },
  { id: "COACH_GEAR", name: "Coach equipment" },
  { id: "NEW", name: "New equipment for the first time" },
  { id: "TRASH", name: "Throw out damaged/used equipment" },
];

describe("stock helpers", () => {
  it("guesses the receiving action", () => {
    expect(guessReceiveAction(actions)).toBe("NEW");
    expect(guessReceiveAction([...actions, { id: "R", name: "Restock" }])).toBe("R");
    expect(guessReceiveAction([])).toBe("");
  });

  it("excludes check-in and check-out from write-offs", () => {
    expect(writeOffActions(actions).map((a) => a.id)).toEqual(["NEW", "TRASH"]);
  });

  it("sorts the most depleted items first", () => {
    const level = (name: string, available: number, min: number) =>
      ({ item: { name }, available, min_quantity: min }) as StockLevel;
    const sorted = sortLevels([level("A", 9, 10), level("B", 2, 10)]);
    expect(sorted.map((l) => l.item.name)).toEqual(["B", "A"]);
  });

  it("parses whole quantities only", () => {
    expect(parseQty("12")).toBe(12);
    expect(parseQty("")).toBeNull();
    expect(parseQty("-1")).toBeNull();
    expect(parseQty("1.5")).toBeNull();
  });
});
