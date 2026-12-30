import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { deleteKit, listItems, listKits, saveKit } from "../api/client";
import type { Item, Kit } from "../api/types";
import { ItemPicker } from "../components/ItemPicker";
import { Button, Field, Notice, Stepper } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { errorText, inputClass } from "../lib/stock";

type Draft = { id: string | null; name: string; items: Kit["items"] };

export function KitsPage() {
  const { token } = useAuth();
  const [kits, setKits] = useState<Kit[] | null>(null);
  const [catalog, setCatalog] = useState<Item[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    Promise.all([listKits(token), listItems(token)])
      .then(([k, items]) => {
        if (cancelled) return;
        setKits(k);
        setCatalog(items);
      })
      .catch((err) => !cancelled && setError(errorText(err, "Could not load kits.")));
    return () => {
      cancelled = true;
    };
  }, [token]);

  function edit(next: Draft | null) {
    setError(null);
    setDraft(next);
    window.scrollTo(0, 0);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!token || !draft) return;
    setBusy(true);
    setError(null);
    try {
      const saved = await saveKit(
        draft.id,
        {
          name: draft.name.trim(),
          items: draft.items.map((l) => ({ item_id: l.item.id, quantity: l.quantity })),
        },
        token,
      );
      setKits((prev) =>
        [...(prev ?? []).filter((k) => k.id !== saved.id), saved].sort((a, b) =>
          a.name.localeCompare(b.name),
        ),
      );
      edit(null);
    } catch (err) {
      setError(errorText(err, "Could not save kit."));
    } finally {
      setBusy(false);
    }
  }

  async function remove(kit: Kit) {
    if (!token || !window.confirm(`Delete "${kit.name}"? Equipment already issued to coaches stays with them.`)) return;
    try {
      await deleteKit(kit.id, token);
      setKits((prev) => prev?.filter((k) => k.id !== kit.id) ?? null);
    } catch (err) {
      setError(errorText(err, "Could not delete kit."));
    }
  }

  const inDraft = new Set(draft?.items.map((l) => l.item.id));

  return (
    <div className="space-y-5 text-left">
      <div>
        <Link to="/coaches" className="text-sm text-amber-400 hover:underline">
          ← All coaches
        </Link>
        <div className="mt-2 flex items-start justify-between gap-3">
          <div>
            <h2 className="text-2xl font-bold text-white">
              {draft ? (draft.id ? "Edit kit" : "New kit") : "Kits"}
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Standard sets of equipment you can issue to a coach all at once.
            </p>
          </div>
          {!draft && kits && (
            <Button className="shrink-0" onClick={() => edit({ id: null, name: "", items: [] })}>
              New kit
            </Button>
          )}
        </div>
      </div>

      {error && !draft && <Notice>{error}</Notice>}
      {!kits && !error && <p className="text-sm text-slate-500">Loading kits…</p>}

      {draft ? (
        <form onSubmit={submit} className="space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-4">
          <Field label="Kit name">
            <input
              required
              maxLength={100}
              placeholder="Coach Kit"
              value={draft.name}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              className={inputClass}
            />
          </Field>
          <ItemPicker
            key={draft.items.length}
            items={catalog.filter((i) => !inDraft.has(i.id))}
            value=""
            onChange={(id) => {
              const item = catalog.find((i) => i.id === id);
              if (item) setDraft({ ...draft, items: [{ item, quantity: 1 }, ...draft.items] });
            }}
          />
          <ul className="divide-y divide-slate-800">
            {draft.items.map((l) => (
              <li key={l.item.id} className="flex items-center justify-between gap-2 py-2">
                <div className="min-w-0">
                  <p className="break-words text-sm font-medium text-white">{l.item.name}</p>
                  <button
                    type="button"
                    aria-label={`Remove ${l.item.name}`}
                    className="text-xs text-slate-400 underline"
                    onClick={() => setDraft({ ...draft, items: draft.items.filter((x) => x !== l) })}
                  >
                    Remove
                  </button>
                </div>
                <Stepper
                  label={l.item.name}
                  min={1}
                  value={l.quantity}
                  onChange={(quantity) =>
                    setDraft({ ...draft, items: draft.items.map((x) => (x === l ? { ...x, quantity } : x)) })
                  }
                />
              </li>
            ))}
          </ul>
          {error && <Notice>{error}</Notice>}
          <div className="flex gap-2">
            <Button type="submit" disabled={busy || !draft.name.trim() || draft.items.length === 0}>
              Save kit
            </Button>
            <Button tone="secondary" onClick={() => edit(null)}>
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <>
          {kits?.length === 0 && (
            <p className="rounded-xl border border-dashed border-slate-700 p-6 text-center text-sm text-slate-400">
              No kits yet. Create one, such as "Coach Kit".
            </p>
          )}
          {kits?.map((kit) => (
            <section key={kit.id} aria-label={kit.name} className="rounded-xl border border-slate-800 bg-slate-900 p-4">
              <h3 className="break-words font-semibold text-white">{kit.name}</h3>
              <ul className="my-3 space-y-1 text-sm text-slate-300">
                {kit.items.map((l) => (
                  <li key={l.item.id} className="flex justify-between gap-3">
                    <span>{l.item.name}</span>
                    <span className="font-semibold tabular-nums text-amber-400">{l.quantity}</span>
                  </li>
                ))}
              </ul>
              <div className="flex flex-wrap gap-2">
                <Button tone="secondary" onClick={() => edit(kit)}>Edit</Button>
                <Button tone="secondary" onClick={() => edit({ ...kit, id: null, name: `${kit.name} copy`.slice(0, 100) })}>
                  Duplicate
                </Button>
                <Button tone="danger" onClick={() => void remove(kit)}>Delete</Button>
              </div>
            </section>
          ))}
        </>
      )}
    </div>
  );
}
