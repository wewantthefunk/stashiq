import { describe, expect, it } from "vitest";

import { searchItems } from "./itemSearch";

const catalog = [
  ["Ball - Soccer (Size 3)", "Soccer"],
  ["Ball - Soccer (Size 4)", "Soccer"],
  ["Baseball Glove", "Baseball"],
  ["Basketball", "Basketball"],
  ["Bean Bag", "Games"],
  ["Cone, Orange", "Field"],
  ["Hula Hoop", "Games"],
  ["Jump Rope", "Games"],
  ["Mesh Pinnie", "Apparel"],
  ["T-Ball Tee", "Baseball"],
  ["Whistle", "Coach Gear"],
  ["Youth Football", "Football"],
].map(([name, category]) => ({ name, category, sku: name === "Whistle" ? "WH-100" : null }));

const find = (q: string) => searchItems(catalog, q).items.map((i) => i.name);

describe("searchItems", () => {
  it("returns the full list for an empty query", () => {
    expect(searchItems(catalog, "  ").items).toEqual(catalog);
  });

  it("matches partial words regardless of case", () => {
    expect(find("WHIS")).toEqual(["Whistle"]);
    expect(find("w")[0]).toBe("Whistle");
  });

  it("ignores word order and punctuation", () => {
    expect(find("soccer ball 3")).toEqual(["Ball - Soccer (Size 3)"]);
    expect(find("orange cone")).toEqual(["Cone, Orange"]);
  });

  it("ignores spacing differences in compound words", () => {
    expect(find("beanbag")[0]).toBe("Bean Bag");
    expect(find("basket ball")[0]).toBe("Basketball");
    expect(find("tball")[0]).toBe("T-Ball Tee");
  });

  it("matches plurals", () => {
    expect(find("cones")[0]).toBe("Cone, Orange");
    expect(find("pinnies")[0]).toBe("Mesh Pinnie");
  });

  it("tolerates typos, including in partial words", () => {
    expect(find("socer")[0]).toContain("Soccer");
    expect(find("whsitle")[0]).toBe("Whistle");
    expect(find("baskt")[0]).toBe("Basketball");
    expect(find("beanbagg")[0]).toBe("Bean Bag");
  });

  it("searches category and SKU", () => {
    expect(find("apparel")).toEqual(["Mesh Pinnie"]);
    expect(find("wh-100")).toEqual(["Whistle"]);
  });

  it("shows only literal matches when there are any", () => {
    expect(find("football")).toEqual(["Youth Football"]);
  });

  it("loosely matches compound words when nothing matches literally", () => {
    expect(find("kickball")).toContain("Ball - Soccer (Size 3)");
  });

  it("ranks name matches above category matches", () => {
    const items = [
      { name: "Tee", category: "Baseball", sku: null },
      { name: "Baseball", category: "Balls", sku: null },
    ];
    expect(searchItems(items, "baseball").items[0].name).toBe("Baseball");
  });

  it("falls back to partial matches when no item has every word", () => {
    const result = searchItems(catalog, "purple whistle");
    expect(result.loose).toBe(true);
    expect(result.items.map((i) => i.name)).toEqual(["Whistle"]);
  });

  it("returns nothing when nothing is close", () => {
    expect(searchItems(catalog, "xylophone")).toEqual({ items: [], loose: false });
  });
});
