import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import {
  deleteBin,
  issueToCoach,
  listBins,
  listLogs,
  listStock,
  removeFromCoach,
  returnFromCoach,
  updateBin,
} from "../api/client";
import type { BinDetail, BinSummary, InventoryAction, InventoryLog, Item, StockLevel } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { errorText, formatUtcDate, inputClass, parseQty, writeOffActions } from "../lib/stock";
import { ItemPicker } from "./ItemPicker";
import { Button, Field, Notice } from "./ui";

type Mode = "view" | "issue" | "return" | "writeoff" | "edit";

export function CoachDetail({
  coach,
  actions,
  onChanged,
}: {
  coach: BinDetail;
  actions: InventoryAction[];
  onChanged: () => Promise<void>;
}) {
  const { token, isAdmin } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<Mode>("view");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [logs, setLogs] = useState<InventoryLog[]>([]);
  const [name, setName] = useState(coach.name);
  const [notes, setNotes] = useState(coach.location_notes ?? "");

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    listLogs(token, { bin_id: coach.id, limit: 30 })
      .then((rows) => !cancelled && setLogs(rows))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [token, coach]);

  if (!token) return null;
  const held = coach.contents
    .filter((c) => c.quantity > 0)
    .sort((a, b) => a.item.name.localeCompare(b.item.name));

  function open(next: Mode) {
    setMessage(null);
    setError(null);
    setName(coach.name);
    setNotes(coach.location_notes ?? "");
    setMode(next);
  }

  async function finish(text: string) {
    setMode("view");
    setMessage(text);
    try {
      await onChanged();
    } catch {
      setError("Saved, but the page couldn't refresh. Reload to see the changes.");
    }
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault();
    try {
      await updateBin(coach.id, { name: name.trim(), location_notes: notes.trim() || null }, token!);
      await finish("Coach updated.");
    } catch (err) {
      setError(errorText(err, "Could not update coach."));
    }
  }

  async function remove() {
    if (!window.confirm(`Remove ${coach.name}? Their equipment history is kept.`)) return;
    try {
      await deleteBin(coach.id, token!);
      navigate("/coaches");
    } catch (err) {
      setError(errorText(err, "Could not remove coach."));
    }
  }

  const panel = { coach, token, onDone: finish, onCancel: () => setMode("view") };

  return (
    <div className="space-y-5 text-left">
      <div>
        <Link to="/coaches" className="text-sm text-amber-400 hover:underline">
          ← All coaches
        </Link>
        <div className="mt-2 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wide text-sky-300">Coach</p>
            <h2 className="break-words text-2xl font-bold text-white">{coach.name}</h2>
            {coach.location_notes && <p className="mt-1 text-sm text-slate-400">{coach.location_notes}</p>}
          </div>
          <Link
            to={`/bins/${encodeURIComponent(coach.id)}/inventory-print?print=1`}
            className="shrink-0 rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-amber-500"
          >
            Print list
          </Link>
        </div>
      </div>

      {message && <Notice tone="success">{message}</Notice>}
      {error && <Notice>{error}</Notice>}

      {mode === "issue" && <IssuePanel {...panel} />}
      {(mode === "return" || mode === "writeoff") && (
        <TakeBackPanel {...panel} held={held} writeOff={mode === "writeoff"} actions={actions} />
      )}
      {mode === "edit" && (
        <form onSubmit={saveEdit} className={panelClass}>
          <Field label="Coach name">
            <input required maxLength={255} value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
          </Field>
          <Field label="Notes (optional)">
            <input maxLength={512} value={notes} onChange={(e) => setNotes(e.target.value)} className={inputClass} />
          </Field>
          <div className="flex gap-2">
            <Button type="submit" disabled={!name.trim()}>Save</Button>
            <Button tone="secondary" onClick={() => setMode("view")}>Cancel</Button>
          </div>
        </form>
      )}

      {mode === "view" && (
        <>
          <div className="grid grid-cols-2 gap-2">
            <Button className="py-3" onClick={() => open("issue")}>Issue equipment</Button>
            <Button tone="secondary" className="py-3" disabled={held.length === 0} onClick={() => open("return")}>
              Return equipment
            </Button>
          </div>

          <section>
            <h3 className={heading}>Issued equipment</h3>
            {held.length === 0 ? (
              <p className="text-sm text-slate-500">Nothing issued right now.</p>
            ) : (
              <ul className="divide-y divide-slate-800 rounded-xl border border-slate-800 bg-slate-900">
                {held.map((c) => (
                  <li key={c.item.id} className="flex items-center justify-between gap-3 px-4 py-3">
                    <div>
                      <p className="font-medium text-white">{c.item.name}</p>
                      <p className="text-xs text-slate-500">{c.item.category}</p>
                    </div>
                    <p className="text-xl font-bold tabular-nums text-amber-400">{c.quantity}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <div className="flex flex-wrap gap-4 text-sm text-slate-400">
            {held.length > 0 && (
              <button type="button" className="underline" onClick={() => open("writeoff")}>
                Remove lost or mistaken items
              </button>
            )}
            {isAdmin && (
              <button type="button" className="underline" onClick={() => open("edit")}>
                Edit coach
              </button>
            )}
            {isAdmin && held.length === 0 && (
              <button type="button" className="text-red-300 underline" onClick={() => void remove()}>
                Remove coach
              </button>
            )}
          </div>

          {logs.length > 0 && (
            <section>
              <h3 className={heading}>Recent history</h3>
              <ul className="space-y-2">
                {logs.map((log) => (
                  <li key={log.id} className="flex gap-3 text-sm">
                    <span className={`w-10 shrink-0 font-mono font-semibold ${log.change_amount > 0 ? "text-emerald-400" : "text-red-400"}`}>
                      {log.change_amount > 0 ? `+${log.change_amount}` : log.change_amount}
                    </span>
                    <span className="min-w-0">
                      <span className="block text-slate-200">{log.item_name}</span>
                      <span className="block break-words text-xs text-slate-500">
                        {formatUtcDate(log.timestamp)} · {log.notes ?? log.action_name} · {log.username}
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}

const panelClass = "space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-4";
const heading = "mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400";

type PanelProps = {
  coach: BinDetail;
  token: string;
  onDone: (message: string) => Promise<void>;
  onCancel: () => void;
};

function useSubmit(onDone: PanelProps["onDone"]) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run(work: () => Promise<unknown>, message: string) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(errorText(err, "Could not save."));
      setBusy(false);
      return;
    }
    await onDone(message);
  }
  return { busy, error, setError, run };
}

const units = (n: number) => `${n} ${n === 1 ? "unit" : "units"}`;

function Stepper({ label, value, max, min = 0, onChange }: {
  label: string; value: number; max?: number; min?: number; onChange: (n: number) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const set = (n: number) => onChange(Math.max(min, Math.min(max ?? 100000, n)));
  const btn = "h-10 w-10 shrink-0 rounded-lg border border-slate-600 text-lg font-bold text-white disabled:opacity-40";
  return (
    <div className="flex shrink-0 items-center gap-1">
      <button type="button" aria-label={`Fewer ${label}`} disabled={value <= min} onClick={() => set(value - 1)} className={btn}>−</button>
      <input
        aria-label={`Quantity of ${label}`}
        inputMode="numeric"
        value={draft ?? value}
        onFocus={(e) => e.target.select()}
        onBlur={() => setDraft(null)}
        onChange={(e) => {
          const n = parseQty(e.target.value.replace(/\D/g, ""));
          setDraft(n === null ? "" : null);
          if (n !== null) set(n);
        }}
        className="h-10 w-14 rounded-lg border border-slate-700 bg-slate-950 text-center text-base tabular-nums text-white"
      />
      <button type="button" aria-label={`More ${label}`} disabled={max !== undefined && value >= max} onClick={() => set(value + 1)} className={btn}>+</button>
    </div>
  );
}

type DraftLine = { item: Item; binId: string | null; quantity: number };

function IssuePanel({ coach, token, onDone, onCancel }: PanelProps) {
  const [stock, setStock] = useState<StockLevel[] | null>(null);
  const [earlier, setEarlier] = useState(false);
  const [lines, setLines] = useState<DraftLine[]>([]);
  const [notes, setNotes] = useState("");
  const { busy, error, setError, run } = useSubmit(onDone);

  useEffect(() => {
    listStock(token).then(setStock).catch((err) => setError(errorText(err, "Could not load stock.")));
  }, [token, setError]);

  const byId = new Map(stock?.map((l) => [l.item.id, l]));
  const used = (itemId: string, binId: string | null) =>
    lines.some((l) => l.item.id === itemId && l.binId === binId);
  const freeBins = (itemId: string) =>
    (byId.get(itemId)?.bins ?? [])
      .filter((b) => !used(itemId, b.bin_id))
      .sort((a, b) => b.quantity - a.quantity);
  const choices = (stock ?? [])
    .filter((l) => (earlier ? !used(l.item.id, null) : freeBins(l.item.id).length > 0))
    .map((l) => l.item);

  const update = (i: number, patch: Partial<DraftLine>) =>
    setLines((prev) => prev.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const total = lines.reduce((sum, l) => sum + l.quantity, 0);

  function add(itemId: string) {
    const level = byId.get(itemId);
    if (!level) return;
    // Prefer the bin used last, since a kit often comes from one place.
    const free = freeBins(itemId);
    const last = lines.at(-1)?.binId;
    const binId = earlier ? null : (free.find((b) => b.bin_id === last) ?? free[0]).bin_id;
    setLines([...lines, { item: level.item, binId, quantity: 1 }]);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(
      () =>
        issueToCoach(
          coach.id,
          {
            items: lines.map((l) => ({ item_id: l.item.id, quantity: l.quantity, from_bin_id: l.binId })),
            notes: notes.trim() || null,
          },
          token,
        ),
      earlier ? `Recorded ${units(total)} for ${coach.name}.` : `Issued ${units(total)} to ${coach.name}.`,
    );
  }

  return (
    <form onSubmit={submit} className={panelClass}>
      <h3 className="font-semibold text-white">Issue equipment</h3>
      <label className="flex items-start gap-2 text-sm text-slate-300">
        <input
          type="checkbox"
          className="mt-1"
          checked={earlier}
          onChange={(e) => {
            setEarlier(e.target.checked);
            setLines([]);
          }}
        />
        <span>
          This was already checked out earlier
          <span className="block text-xs text-slate-500">Records it here without taking anything out of storage.</span>
        </span>
      </label>

      {stock === null ? (
        !error && <p className="text-sm text-slate-500">Loading stock…</p>
      ) : choices.length > 0 ? (
        <ItemPicker key={`${earlier}-${lines.length}`} items={choices} value="" onChange={add} />
      ) : (
        lines.length === 0 && <p className="text-sm text-slate-500">No equipment available in storage.</p>
      )}

      <ul className="space-y-3">
        {lines.map((l, i) => {
          const level = byId.get(l.item.id);
          const source = level?.bins.find((b) => b.bin_id === l.binId);
          return (
            <li key={`${l.item.id}-${l.binId}`} className="space-y-2 rounded-lg border border-slate-800 bg-slate-950 p-3">
              <div className="flex justify-between gap-2">
                <p className="font-medium text-white">{l.item.name}</p>
                <button
                  type="button"
                  aria-label={`Remove ${l.item.name}`}
                  onClick={() => setLines(lines.filter((_, j) => j !== i))}
                  className="text-xs text-slate-400 underline"
                >
                  Remove
                </button>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                {source && level && (
                  <select
                    aria-label={`Take ${l.item.name} from`}
                    value={l.binId ?? ""}
                    onChange={(e) => {
                      const next = level.bins.find((b) => b.bin_id === e.target.value)!;
                      update(i, { binId: next.bin_id, quantity: Math.min(l.quantity, next.quantity) });
                    }}
                    className={`${inputClass} flex-1 basis-40`}
                  >
                    {level.bins
                      .filter((b) => b.bin_id === l.binId || !used(l.item.id, b.bin_id))
                      .map((b) => (
                        <option key={b.bin_id} value={b.bin_id}>
                          {b.bin_name} ({b.quantity} left)
                        </option>
                      ))}
                  </select>
                )}
                <Stepper label={l.item.name} min={1} max={source?.quantity} value={l.quantity} onChange={(quantity) => update(i, { quantity })} />
              </div>
            </li>
          );
        })}
      </ul>

      <Field label="Note (optional)">
        <input maxLength={200} value={notes} onChange={(e) => setNotes(e.target.value)} className={inputClass} />
      </Field>
      {error && <Notice>{error}</Notice>}
      <div className="flex gap-2">
        <Button type="submit" disabled={busy || total === 0}>
          {earlier ? "Record" : "Issue"} {total > 0 ? units(total) : ""}
        </Button>
        <Button tone="secondary" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

function TakeBackPanel({ coach, token, onDone, onCancel, held, writeOff, actions }: PanelProps & {
  held: BinDetail["contents"]; writeOff: boolean; actions: InventoryAction[];
}) {
  const reasons = writeOffActions(actions);
  const [qty, setQty] = useState<Record<string, number>>({});
  const [bins, setBins] = useState<BinSummary[]>([]);
  const [target, setTarget] = useState(
    () => (writeOff ? reasons.find((a) => /trash|lost|damag|broken|dispos/i.test(`${a.id} ${a.name}`))?.id : "") ?? "",
  );
  const [notes, setNotes] = useState("");
  const { busy, error, setError, run } = useSubmit(onDone);

  useEffect(() => {
    if (writeOff) return;
    listBins(token)
      .then((rows) => setBins(rows.filter((b) => !b.is_coach)))
      .catch((err) => setError(errorText(err, "Could not load bins.")));
  }, [token, writeOff, setError]);

  const items = held
    .filter((c) => (qty[c.item.id] ?? 0) > 0)
    .map((c) => ({ item_id: c.item.id, quantity: qty[c.item.id] }));
  const total = items.reduce((sum, l) => sum + l.quantity, 0);

  function submit(e: FormEvent) {
    e.preventDefault();
    const note = notes.trim() || null;
    if (!writeOff) {
      void run(
        () => returnFromCoach(coach.id, { to_bin_id: target, items, notes: note }, token),
        `Returned ${units(total)} to storage.`,
      );
      return;
    }
    void run(
      () => removeFromCoach(coach.id, { action_id: target, items, notes: note }, token),
      `Removed ${units(total)} from ${coach.name}.`,
    );
  }

  return (
    <form onSubmit={submit} className={panelClass}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold text-white">{writeOff ? "Remove equipment" : "Return equipment"}</h3>
        {!writeOff && (
          <button
            type="button"
            className="text-sm text-amber-400 underline"
            onClick={() => setQty(Object.fromEntries(held.map((c) => [c.item.id, c.quantity])))}
          >
            Select all
          </button>
        )}
      </div>
      {writeOff && <p className="text-sm text-slate-400">Removed items won't go back into storage.</p>}
      <ul className="space-y-3">
        {held.map((c) => (
          <li key={c.item.id} className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="break-words text-sm font-medium text-white">{c.item.name}</p>
              <p className="text-xs text-slate-500">Has {c.quantity}</p>
            </div>
            <Stepper
              label={c.item.name}
              value={qty[c.item.id] ?? 0}
              max={c.quantity}
              onChange={(n) => setQty({ ...qty, [c.item.id]: n })}
            />
          </li>
        ))}
      </ul>
      <Field label={writeOff ? "Reason" : "Return to bin"}>
        <select required value={target} onChange={(e) => setTarget(e.target.value)} className={inputClass}>
          <option value="">{writeOff ? "Select reason…" : "Select bin…"}</option>
          {(writeOff ? reasons : bins).map((o) => (
            <option key={o.id} value={o.id}>
              {writeOff ? o.name : `${o.name} (${o.id})`}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Note (optional)">
        <input maxLength={200} value={notes} onChange={(e) => setNotes(e.target.value)} className={inputClass} />
      </Field>
      {error && <Notice>{error}</Notice>}
      <div className="flex gap-2">
        <Button type="submit" tone={writeOff ? "danger" : "primary"} disabled={busy || total === 0 || !target}>
          {writeOff ? "Remove" : "Return"} {total > 0 ? units(total) : ""}
        </Button>
        <Button tone="secondary" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}
