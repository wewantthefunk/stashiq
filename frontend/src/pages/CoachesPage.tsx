import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { createCoach, listBins, listStock } from "../api/client";
import type { BinSummary } from "../api/types";
import { Button, Field, Notice } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { errorText, inputClass } from "../lib/stock";

export function CoachesPage() {
  const { token } = useAuth();
  const navigate = useNavigate();
  const [coaches, setCoaches] = useState<BinSummary[] | null>(null);
  const [units, setUnits] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    Promise.all([listBins(token), listStock(token)])
      .then(([bins, stock]) => {
        if (cancelled) return;
        const totals: Record<string, number> = {};
        for (const h of stock.flatMap((l) => l.coaches)) {
          totals[h.bin_id] = (totals[h.bin_id] ?? 0) + h.quantity;
        }
        setUnits(totals);
        setCoaches(bins.filter((b) => b.is_coach).sort((a, b) => a.name.localeCompare(b.name)));
      })
      .catch((err) => !cancelled && setError(errorText(err, "Could not load coaches.")));
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!token || !name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const coach = await createCoach({ name: name.trim(), notes: notes.trim() || null }, token);
      navigate(`/bins/${encodeURIComponent(coach.id)}`);
    } catch (err) {
      setError(errorText(err, "Could not add coach."));
      setBusy(false);
    }
  }

  const shown = coaches?.filter((c) => c.name.toLowerCase().includes(filter.trim().toLowerCase()));

  return (
    <div className="space-y-5 text-left">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-white">Coaches</h2>
          <p className="mt-1 text-sm text-slate-400">Equipment issued to each coach.</p>
        </div>
        {!adding && (
          <Button className="shrink-0" onClick={() => setAdding(true)}>
            Add coach
          </Button>
        )}
      </div>

      <Link to="/kits" className="inline-block text-sm text-amber-400 underline">
        Manage kits
      </Link>

      {error && <Notice>{error}</Notice>}

      {adding && (
        <form onSubmit={submit} className="space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-4">
          <Field label="Coach name">
            <input required autoFocus maxLength={255} value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
          </Field>
          <Field label="Notes (optional)">
            <input maxLength={512} value={notes} onChange={(e) => setNotes(e.target.value)} className={inputClass} />
          </Field>
          <div className="flex gap-2">
            <Button type="submit" disabled={busy || !name.trim()}>
              Save coach
            </Button>
            <Button tone="secondary" onClick={() => setAdding(false)}>
              Cancel
            </Button>
          </div>
        </form>
      )}

      {!coaches && !error && <p className="text-sm text-slate-500">Loading coaches…</p>}
      {coaches?.length === 0 && !adding && (
        <p className="rounded-xl border border-dashed border-slate-700 p-6 text-center text-sm text-slate-400">
          No coaches yet. Add one to start tracking their equipment.
        </p>
      )}
      {coaches && coaches.length > 8 && (
        <input type="search" aria-label="Find a coach" placeholder="Find a coach…" value={filter} onChange={(e) => setFilter(e.target.value)} className={inputClass} />
      )}
      <ul className="space-y-2">
        {shown?.map((c) => (
          <li key={c.id}>
            <Link
              to={`/bins/${encodeURIComponent(c.id)}`}
              className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900 px-4 py-3 hover:border-amber-500/50"
            >
              <span className="min-w-0">
                <span className="block font-semibold text-white">{c.name}</span>
                {c.location_notes && <span className="block text-sm text-slate-400">{c.location_notes}</span>}
              </span>
              <span className="shrink-0 text-right">
                <span className="block text-xl font-bold tabular-nums text-amber-400">{units[c.id] ?? 0}</span>
                <span className="block text-[11px] text-slate-500">units issued</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
