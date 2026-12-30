import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { issueToCoach, listBins, listKits, listStock } from "../api/client";
import type { BinDetail, BinSummary, IssueLine, Kit, StockLevel } from "../api/types";
import { allocate } from "../lib/kits";
import { errorText, inputClass } from "../lib/stock";
import { Button, Field, Notice } from "./ui";

const EARLIER = "__earlier__";

export function IssueKitPanel({
  coach,
  token,
  onDone,
  onCancel,
}: {
  coach: BinDetail;
  token: string;
  onDone: (message: string) => Promise<void>;
  onCancel: () => void;
}) {
  const [data, setData] = useState<{ kits: Kit[]; stock: StockLevel[]; bins: BinSummary[] } | null>(null);
  const [kitId, setKitId] = useState("");
  const [source, setSource] = useState("");
  const [skipped, setSkipped] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([listKits(token), listStock(token), listBins(token)])
      .then(([kits, stock, bins]) => {
        if (cancelled) return;
        setData({ kits, stock, bins: bins.filter((b) => !b.is_coach && !b.is_empty) });
        if (kits.length === 1) setKitId(kits[0].id);
      })
      .catch((err) => !cancelled && setError(errorText(err, "Could not load kits.")));
    return () => {
      cancelled = true;
    };
  }, [token]);

  const kit = data?.kits.find((k) => k.id === kitId);
  const earlier = source === EARLIER;
  const stockById = new Map(data?.stock.map((l) => [l.item.id, l]));
  const heldById = new Map(coach.contents.map((c) => [c.item.id, c.quantity]));

  const rows = (kit?.items ?? []).map(({ item, quantity }) => {
    const plan = earlier
      ? { sources: [], short: 0 }
      : allocate(stockById.get(item.id)?.bins ?? [], quantity, source);
    return { item, quantity, ...plan, held: heldById.get(item.id) ?? 0, on: !skipped.has(item.id) };
  });
  const chosen = rows.filter((r) => r.on);
  const shortCount = chosen.filter((r) => r.short > 0).length;
  const total = chosen.reduce((sum, r) => sum + r.quantity - r.short, 0);
  const alreadyHeld = chosen.some((r) => r.held > 0);

  function toggle(id: string) {
    const next = new Set(skipped);
    if (!next.delete(id)) next.add(id);
    setSkipped(next);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!kit) return;
    const items: IssueLine[] = chosen.flatMap((r): IssueLine[] =>
      earlier
        ? [{ item_id: r.item.id, quantity: r.quantity, from_bin_id: null }]
        : r.sources.map((s) => ({ item_id: r.item.id, quantity: s.quantity, from_bin_id: s.bin_id })),
    );
    setBusy(true);
    setError(null);
    try {
      await issueToCoach(coach.id, { kit_id: kit.id, items, notes: null }, token);
    } catch (err) {
      setError(errorText(err, "Could not issue kit."));
      // Stock may have moved; refresh so the preview is accurate.
      listStock(token)
        .then((stock) => setData((d) => d && { ...d, stock }))
        .catch(() => undefined);
      setBusy(false);
      return;
    }
    const what = `${total} ${total === 1 ? "unit" : "units"}`;
    await onDone(
      earlier ? `Recorded ${kit.name} (${what}) for ${coach.name}.` : `Issued ${kit.name} (${what}) to ${coach.name}.`,
    );
  }

  return (
    <form onSubmit={submit} className="space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold text-white">Issue a kit</h3>
        <Link to="/kits" className="text-sm text-amber-400 underline">Manage kits</Link>
      </div>

      {!data && !error && <p className="text-sm text-slate-500">Loading kits…</p>}
      {data?.kits.length === 0 && (
        <p className="text-sm text-slate-400">
          No kits yet.{" "}
          <Link to="/kits" className="text-amber-400 underline">Create a kit</Link>
        </p>
      )}

      {data && data.kits.length > 0 && (
        <Field label="Kit">
          <select
            value={kitId}
            onChange={(e) => {
              setKitId(e.target.value);
              setSkipped(new Set());
              setError(null);
            }}
            className={inputClass}
          >
            <option value="">Select a kit…</option>
            {data.kits.map((k) => (
              <option key={k.id} value={k.id}>{k.name}</option>
            ))}
          </select>
        </Field>
      )}

      {kit && data && (
        <>
          <Field
            label="Take from"
            hint={
              earlier
                ? "Records the kit without taking anything out of storage."
                : source
                  ? "Anything missing there comes from other bins."
                  : undefined
            }
          >
            <select value={source} onChange={(e) => setSource(e.target.value)} className={inputClass}>
              <option value="">Any storage bin</option>
              {data.bins.map((b) => (
                <option key={b.id} value={b.id}>{b.name} ({b.id}) first</option>
              ))}
              <option value={EARLIER}>Already checked out earlier</option>
            </select>
          </Field>

          {alreadyHeld && (
            <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
              {coach.name} already has some of these items. Issuing adds more.
            </p>
          )}

          <ul className="divide-y divide-slate-800">
            {rows.map((r) => (
              <li key={r.item.id}>
                <label className={`flex cursor-pointer items-start gap-3 py-2.5 ${r.on ? "" : "opacity-50"}`}>
                  <input type="checkbox" className="mt-1" checked={r.on} onChange={() => toggle(r.item.id)} />
                  <span className="min-w-0 flex-1">
                    <span className="block break-words text-sm font-medium text-white">{r.item.name}</span>
                    {r.sources.length > 0 && (
                      <span className="block text-xs text-slate-400">
                        {r.sources
                          .map((s) => (r.sources.length > 1 ? `${s.quantity} from ${s.bin_name}` : `From ${s.bin_name}`))
                          .join(", ")}
                      </span>
                    )}
                    {r.short > 0 && (
                      <span className="block text-xs font-medium text-red-300">
                        {r.short === r.quantity ? "Out of stock" : `Short ${r.short}`}
                      </span>
                    )}
                    {r.held > 0 && <span className="block text-xs text-amber-300">Already has {r.held}</span>}
                  </span>
                  <span className="font-semibold tabular-nums text-amber-400">{r.quantity}</span>
                </label>
              </li>
            ))}
          </ul>

          {shortCount > 0 && (
            <p className="text-sm text-red-300">
              Not enough stock for {shortCount} {shortCount === 1 ? "item" : "items"}.
              {total > 0 && " You can issue what's available now and add the rest later."}
            </p>
          )}
        </>
      )}

      {error && <Notice>{error}</Notice>}
      <div className="flex gap-2">
        {kit && (
          <Button type="submit" disabled={busy || total === 0}>
            {earlier ? "Record kit" : shortCount > 0 ? `Issue available (${total})` : `Issue kit (${total})`}
          </Button>
        )}
        <Button tone="secondary" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}
