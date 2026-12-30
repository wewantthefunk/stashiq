import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { flushSync } from "react-dom";

import type { Item } from "../api/types";
import { searchItems } from "../lib/itemSearch";

type Props = {
  items: Item[];
  value: string;
  onChange: (itemId: string) => void;
};

/** Searchable replacement for a long item dropdown. */
export function ItemPicker({ items, value, onChange }: Props) {
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);

  const selected = items.find((item) => item.id === value);
  const { items: results, loose } = useMemo(
    () => searchItems(items, query),
    [items, query],
  );
  const searching = query.trim() !== "";

  useEffect(() => {
    if (active < 0) return;
    listRef.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function choose(item: Item) {
    onChange(item.id);
    setOpen(false);
    setActive(-1);
  }

  function change() {
    // Mount the input now so it can take focus within the same tap (needed on iOS).
    flushSync(() => {
      onChange("");
      setOpen(true);
    });
    inputRef.current?.focus();
    inputRef.current?.select();
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setOpen(true);
      if (results.length === 0) return;
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive((i) =>
        i < 0 ? (step > 0 ? 0 : results.length - 1) : (i + step + results.length) % results.length,
      );
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (!open) return;
      const pick = results[active] ?? (results.length === 1 ? results[0] : undefined);
      // With several candidates, just dismiss the phone keyboard.
      if (pick) choose(pick);
      else inputRef.current?.blur();
    } else if (e.key === "Escape" || e.key === "Tab") {
      setOpen(false);
      setActive(-1);
    }
  }

  if (selected) {
    return (
      <div className="flex items-center justify-between gap-3 rounded-lg border border-amber-500/60 bg-slate-950 px-3 py-2 text-left">
        <ItemLabel item={selected} />
        <button
          type="button"
          onClick={change}
          className="shrink-0 rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-amber-500"
        >
          Change
        </button>
      </div>
    );
  }

  return (
    <div className="text-left">
      <div className="flex gap-2">
        <input
          ref={inputRef}
          type="text"
          role="combobox"
          aria-label="Search equipment"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
          autoComplete="off"
          autoCorrect="off"
          autoCapitalize="none"
          spellCheck={false}
          enterKeyHint="done"
          value={query}
          placeholder="Search equipment…"
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
            setActive(-1);
            if (listRef.current) listRef.current.scrollTop = 0;
          }}
          onKeyDown={onKeyDown}
          // 16px text keeps iOS from zooming in on focus.
          className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-base text-white outline-none focus:border-amber-500"
        />
        <button
          type="button"
          aria-label={query ? "Clear search" : open ? "Hide item list" : "Show all items"}
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            setActive(-1);
            if (query) {
              setQuery("");
              setOpen(true);
            } else {
              setOpen((o) => !o);
            }
          }}
          className="w-11 shrink-0 rounded-lg border border-slate-700 bg-slate-950 text-slate-300 hover:border-amber-500"
        >
          <span aria-hidden>{query ? "✕" : open ? "▴" : "▾"}</span>
        </button>
      </div>

      {open && (
        <div className="mt-2 overflow-hidden rounded-lg border border-slate-700 bg-slate-950">
          <p role="status" className="border-b border-slate-800 px-3 py-1.5 text-xs text-slate-400">
            {!searching
              ? `${items.length} ${items.length === 1 ? "item" : "items"}`
              : results.length === 0
                ? `No items match “${query.trim()}”.`
                : loose
                  ? "No exact matches. Showing items that match some of your words."
                  : `${results.length} of ${items.length} ${items.length === 1 ? "item" : "items"}`}
          </p>
          <ul
            ref={listRef}
            id={listId}
            role="listbox"
            aria-label="Equipment"
            className="max-h-64 overflow-y-auto overscroll-contain"
          >
            {results.map((item, i) => (
              <li
                key={item.id}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(item)}
                className={`cursor-pointer border-b border-slate-800/70 px-3 py-2.5 last:border-b-0 hover:bg-slate-800 ${
                  i === active ? "bg-slate-800" : ""
                }`}
              >
                <ItemLabel item={item} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ItemLabel({ item }: { item: Item }) {
  return (
    <span className="block min-w-0">
      <span className="block break-words text-sm font-medium text-white">{item.name}</span>
      <span className="block break-words text-xs text-slate-400">
        {item.category}
        {item.sku ? ` · ${item.sku}` : ""}
      </span>
    </span>
  );
}
