import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import {
  ApiError,
  cancelOrder,
  listActions,
  listBins,
  listStock,
  placeOrder,
  receiveOrder,
  removeThresholds,
  setThresholds,
} from "../api/client";
import type { BinSummary, InventoryAction, StockLevel, StockStatus } from "../api/types";
import { Button, Field, Notice } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { searchItems } from "../lib/itemSearch";
import {
  errorText,
  formatUtcDate,
  guessReceiveAction,
  inputClass,
  parseQty,
  sortLevels,
  STOCK_COLUMNS,
  userActions,
} from "../lib/stock";

const columnTone: Record<StockStatus, string> = {
  out: "border-t-red-500 text-red-300",
  low: "border-t-amber-500 text-amber-300",
  on_order: "border-t-sky-500 text-sky-300",
  stocked: "border-t-emerald-500 text-emerald-300",
};

export function StockPage() {
  const { token } = useAuth();
  const [levels, setLevels] = useState<StockLevel[] | null>(null);
  const [bins, setBins] = useState<BinSummary[]>([]);
  const [actions, setActions] = useState<InventoryAction[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [query, setQuery] = useState("");
  const [conflict, setConflict] = useState<string | null>(null);
  const unsaved = useState(() => new Set<string>())[0];

  const reload = useCallback(async () => {
    if (!token) return;
    try {
      const [stock, binRows, actionRows] = await Promise.all([
        listStock(token),
        listBins(token),
        listActions(token),
      ]);
      setLevels(stock);
      setBins(binRows.filter((b) => !b.is_coach));
      setActions(userActions(actionRows));
      setError(null);
    } catch (err) {
      setError(errorText(err, "Could not load stock."));
    }
  }, [token]);

  useEffect(() => {
    void reload();
    // Pick up orders the other person placed while this tab was in the background.
    const onVisible = () => {
      if (document.visibilityState === "visible") void reload();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [reload]);

  const replace = (next: StockLevel) =>
    setLevels((prev) => prev?.map((l) => (l.item.id === next.item.id ? next : l)) ?? prev);

  const visible = useMemo(() => {
    if (!levels) return [];
    const byId = new Map(levels.map((l) => [l.item.id, l]));
    return searchItems(levels.map((l) => l.item), query).items.map((i) => byId.get(i.id)!);
  }, [levels, query]);

  if (!token) return null;
  if (!levels) {
    return error ? <Notice>{error}</Notice> : <p className="text-sm text-slate-500">Loading stock…</p>;
  }

  const monitored = levels.filter((l) => l.status).length;

  return (
    <div className="space-y-5 text-left">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-white">{editing ? "Set minimums" : "Stock"}</h2>
          <p className="mt-1 text-sm text-slate-400">
            {editing
              ? "An item is low at or below its minimum. Leave the minimum blank to skip it."
              : "Available across all storage bins. Equipment with coaches isn't counted."}
          </p>
        </div>
        <Button
          tone={editing || monitored === 0 ? "primary" : "secondary"}
          onClick={() => {
            if (unsaved.size > 0 && !window.confirm("Leave without saving your changes?")) return;
            setConflict(null);
            setEditing(!editing);
            setQuery("");
          }}
        >
          {editing ? "Done" : "Set minimums"}
        </Button>
      </div>

      {error && <Notice>{error}</Notice>}
      {conflict && <Notice>{conflict}</Notice>}

      {(editing || monitored > 0) && (
        <input
          type="search"
          aria-label="Filter items"
          placeholder="Filter items…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className={`${inputClass} sm:max-w-sm`}
        />
      )}

      {editing ? (
        <ul className="grid gap-2 md:grid-cols-2">
          {levels.map((l) => (
            <li
              key={l.item.id}
              hidden={!visible.includes(l)}
              className="rounded-xl border border-slate-800 bg-slate-900 p-3"
            >
              <p className="font-medium text-white">{l.item.name}</p>
              <p className="mb-2 text-xs text-slate-400">
                {l.item.category} · {l.available} available
              </p>
              <ThresholdForm level={l} token={token} onSaved={replace} unsaved={unsaved} />
            </li>
          ))}
          {visible.length === 0 && <li className="text-sm text-slate-500">No items found.</li>}
        </ul>
      ) : monitored === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-700 p-6 text-center text-sm text-slate-400">
          No items are being watched yet. Set a minimum on the items you want to keep in stock.
        </p>
      ) : (
        <div className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STOCK_COLUMNS.map(({ status, label }) => {
            const cards = sortLevels(visible.filter((l) => l.status === status));
            return (
              <section
                key={status}
                aria-label={label}
                className={`rounded-xl border-t-4 bg-slate-900/60 p-3 ${columnTone[status]}`}
              >
                <h3 className="flex justify-between text-sm font-semibold uppercase tracking-wide">
                  {label} <span className="tabular-nums">{cards.length}</span>
                </h3>
                {cards.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-500">Nothing here.</p>
                ) : (
                  <ul className="mt-3 space-y-3">
                    {cards.map((l) => (
                      <StockCard
                        key={`${l.item.id}-${status}`}
                        level={l}
                        bins={bins}
                        actions={actions}
                        token={token}
                        onSaved={(next) => {
                          setConflict(null);
                          replace(next);
                        }}
                        onConflict={(message) => {
                          setConflict(`${l.item.name}: ${message}`);
                          void reload();
                        }}
                      />
                    ))}
                  </ul>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}

function useSave(onSaved: (l: StockLevel) => void, onConflict?: (message: string) => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function save(run: () => Promise<StockLevel>) {
    setBusy(true);
    setError(null);
    try {
      onSaved(await run());
      return true;
    } catch (err) {
      const message = errorText(err, "Could not save.");
      // Someone else changed this item; the card may move, so report it page-wide.
      if (onConflict && err instanceof ApiError && (err.status === 409 || err.status === 404)) {
        onConflict(message);
      } else {
        setError(message);
      }
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, setError, save };
}

function QtyInput({
  value,
  onChange,
  required,
}: {
  value: string;
  onChange: (v: string) => void;
  required?: boolean;
}) {
  return (
    <input
      inputMode="numeric"
      pattern="[0-9]*"
      required={required}
      value={value}
      onChange={(e) => onChange(e.target.value.replace(/\D/g, ""))}
      className={inputClass}
    />
  );
}

function ThresholdForm({
  level,
  token,
  onSaved,
  unsaved,
}: {
  level: StockLevel;
  token: string;
  onSaved: (l: StockLevel) => void;
  unsaved?: Set<string>;
}) {
  const savedMin = level.min_quantity?.toString() ?? "";
  const savedTarget = level.target_quantity?.toString() ?? "";
  const [min, setMin] = useState(savedMin);
  const [target, setTarget] = useState(savedTarget);
  const [done, setDone] = useState(false);
  const { busy, error, setError, save } = useSave(onSaved);
  const dirty = min !== savedMin || target !== savedTarget;
  const id = level.item.id;
  useEffect(() => {
    if (!unsaved || !dirty) return;
    unsaved.add(id);
    return () => {
      unsaved.delete(id);
    };
  }, [unsaved, dirty, id]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const lo = parseQty(min);
    const hi = parseQty(target);
    if (lo === null) {
      if (hi !== null) return setError("Enter a minimum too.");
      if (await save(() => removeThresholds(level.item.id, token))) setDone(true);
      return;
    }
    if (hi !== null && hi <= lo) return setError("Restock target must be higher than the minimum.");
    if (await save(() => setThresholds(level.item.id, { min_quantity: lo, target_quantity: hi }, token))) {
      setMin(String(lo));
      setTarget(hi === null ? "" : String(hi));
      setDone(true);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <div className="flex items-end gap-2">
        <div className="flex-1">
          <Field label="Minimum">
            <QtyInput value={min} onChange={setMin} />
          </Field>
        </div>
        <div className="flex-1">
          <Field label="Restock to">
            <QtyInput value={target} onChange={setTarget} />
          </Field>
        </div>
        <Button type="submit" disabled={!dirty || busy} className="py-2.5">
          {done && !dirty ? "Saved" : "Save"}
        </Button>
      </div>
      {error && <Notice>{error}</Notice>}
    </form>
  );
}

function StockCard({
  level,
  bins,
  actions,
  token,
  onSaved,
  onConflict,
}: {
  level: StockLevel;
  bins: BinSummary[];
  actions: InventoryAction[];
  token: string;
  onSaved: (l: StockLevel) => void;
  onConflict: (message: string) => void;
}) {
  const { item, order } = level;
  const [mode, setMode] = useState<"view" | "order" | "receive" | "edit">("view");
  const [qty, setQty] = useState("");
  const [note, setNote] = useState("");
  const [binId, setBinId] = useState(level.bins[0]?.bin_id ?? "");
  const [actionId, setActionId] = useState(() => guessReceiveAction(actions));
  const [keepOpen, setKeepOpen] = useState(true);
  const { busy, error, setError, save } = useSave((l) => {
    setMode("view");
    onSaved(l);
  }, onConflict);

  const n = parseQty(qty) ?? 0;
  const partial = order !== null && n > 0 && n < order.quantity;

  function start(next: "order" | "receive") {
    setError(null);
    setNote("");
    setKeepOpen(true);
    setQty(String((next === "receive" ? order?.quantity : level.suggested_order_quantity) ?? ""));
    setMode(next);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (n <= 0) return setError("Enter a quantity above zero.");
    void save(() =>
      mode === "receive"
        ? receiveOrder(
            item.id,
            { bin_id: binId, quantity: n, action_id: actionId, close_order: !(partial && keepOpen) },
            token,
          )
        : placeOrder(item.id, { quantity: n, note: note.trim() || null }, token),
    );
  }

  return (
    <li aria-label={item.name} className="space-y-2 rounded-lg border border-slate-800 bg-slate-950 p-3 text-slate-300">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="break-words font-medium text-white">{item.name}</p>
          <p className="text-xs text-slate-500">{item.category}</p>
        </div>
        <div className="shrink-0 text-right">
          <p className="text-2xl font-bold leading-none tabular-nums text-white">{level.available}</p>
          <p className="text-[11px] text-slate-500">available</p>
        </div>
      </div>
      <p className="text-xs text-slate-400">
        Min {level.min_quantity}
        {level.target_quantity !== null && ` · Restock to ${level.target_quantity}`}
      </p>
      {level.suggested_order_quantity !== null && (
        <p className="text-sm font-semibold text-amber-300">Order {level.suggested_order_quantity}</p>
      )}
      {order && (
        <div className="rounded-md bg-sky-500/10 px-2 py-1.5 text-xs text-sky-200">
          <p className="text-sm font-semibold">{order.quantity} on order</p>
          <p className="break-words">
            {order.ordered_by} · {formatUtcDate(order.ordered_at)}
          </p>
          {order.note && <p className="mt-0.5 break-words italic">{order.note}</p>}
        </div>
      )}
      {(level.bins.length > 0 || level.coaches.length > 0) && (
        <details className="text-xs text-slate-400">
          <summary className="cursor-pointer">
            Where it is{level.with_coaches > 0 && ` · ${level.with_coaches} with coaches`}
          </summary>
          <ul className="mt-1 space-y-0.5">
            {[...level.bins, ...level.coaches].map((h, i) => (
              <li key={h.bin_id} className="flex justify-between gap-2">
                <Link to={`/bins/${encodeURIComponent(h.bin_id)}`} className="text-amber-400 hover:underline">
                  {h.bin_name}
                  {i >= level.bins.length && " (coach)"}
                </Link>
                <span className="tabular-nums">{h.quantity}</span>
              </li>
            ))}
          </ul>
        </details>
      )}

      {error && <Notice>{error}</Notice>}

      {mode === "view" && (
        <div className="flex flex-wrap gap-2">
          {order ? (
            <>
              <Button onClick={() => start("receive")}>Received</Button>
              <Button
                tone="danger"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(`Cancel the order for ${order.quantity} × ${item.name}?`)) {
                    void save(() => cancelOrder(item.id, token));
                  }
                }}
              >
                Cancel order
              </Button>
            </>
          ) : (
            <Button tone={level.needs_order ? "primary" : "secondary"} onClick={() => start("order")}>
              Mark ordered
            </Button>
          )}
          <Button tone="secondary" onClick={() => setMode("edit")}>
            Edit
          </Button>
        </div>
      )}

      {mode === "edit" && (
        <>
          <ThresholdForm
            level={level}
            token={token}
            onSaved={(l) => {
              setMode("view");
              onSaved(l);
            }}
          />
          <button type="button" onClick={() => setMode("view")} className="text-xs text-slate-400 underline">
            Close
          </button>
        </>
      )}

      {(mode === "order" || mode === "receive") && (
        <form onSubmit={submit} className="space-y-2">
          <Field label={mode === "receive" ? "Quantity received" : "Quantity ordered"}>
            <QtyInput value={qty} onChange={setQty} required />
          </Field>
          {mode === "order" ? (
            <Field label="Note (optional)">
              <input
                value={note}
                maxLength={255}
                placeholder="Supplier or order number"
                onChange={(e) => setNote(e.target.value)}
                className={inputClass}
              />
            </Field>
          ) : (
            <>
              <Field label="Put in bin">
                <select required value={binId} onChange={(e) => setBinId(e.target.value)} className={inputClass}>
                  <option value="">Select bin…</option>
                  {bins.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.id})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Action">
                <select required value={actionId} onChange={(e) => setActionId(e.target.value)} className={inputClass}>
                  <option value="">Select action…</option>
                  {actions.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </Field>
              {partial && (
                <label className="flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={keepOpen} onChange={(e) => setKeepOpen(e.target.checked)} />
                  Keep the other {order.quantity - n} on order
                </label>
              )}
            </>
          )}
          <div className="flex gap-2">
            <Button type="submit" disabled={busy}>
              {mode === "receive" ? "Add to stock" : "Save order"}
            </Button>
            <Button tone="secondary" onClick={() => setMode("view")}>
              Back
            </Button>
          </div>
        </form>
      )}
    </li>
  );
}
