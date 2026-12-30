import type { InventoryAction, StockLevel, StockStatus } from "../api/types";

export const COACH_ACTION_ID = "COACH_GEAR";

export const STOCK_COLUMNS: { status: StockStatus; label: string }[] = [
  { status: "out", label: "Out" },
  { status: "low", label: "Low" },
  { status: "on_order", label: "On order" },
  { status: "stocked", label: "Stocked" },
];

export function userActions(actions: InventoryAction[]) {
  return actions.filter((a) => a.id !== COACH_ACTION_ID);
}

function matches(action: InventoryAction, pattern: RegExp) {
  return pattern.test(`${action.id} ${action.name}`.toLowerCase());
}

export function guessReceiveAction(actions: InventoryAction[]) {
  return (
    actions.find((a) => matches(a, /restock|receiv|purchas|order/)) ??
    actions.find((a) => matches(a, /\bnew\b/))
  )?.id ?? "";
}

export function writeOffActions(actions: InventoryAction[]) {
  return userActions(actions).filter(
    (a) => !/check(ed)?[-_ ]?(in|out)|return/.test(`${a.id} ${a.name}`.toLowerCase()),
  );
}

/** Lowest stock relative to its minimum comes first. */
export function sortLevels(levels: StockLevel[]) {
  const ratio = (l: StockLevel) => l.available / Math.max(1, l.min_quantity ?? 0);
  return [...levels].sort(
    (a, b) => ratio(a) - ratio(b) || a.item.name.localeCompare(b.item.name),
  );
}

/** The API returns naive UTC timestamps. */
export function formatUtcDate(iso: string) {
  const date = new Date(/Z|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function parseQty(value: string): number | null {
  return /^\d+$/.test(value.trim()) ? Number(value) : null;
}

export const inputClass =
  "w-full min-w-0 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-base font-normal text-white outline-none focus:border-amber-500";

export function errorText(err: unknown, fallback: string) {
  return err instanceof Error && !(err instanceof TypeError) && err.message ? err.message : fallback;
}
