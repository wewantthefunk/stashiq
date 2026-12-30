import { useState } from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

import { parseQty } from "../lib/stock";

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block text-left text-xs font-medium text-slate-300">
      {label}
      <span className="mt-1 block">{children}</span>
      {hint && <span className="mt-1 block font-normal text-slate-500">{hint}</span>}
    </label>
  );
}

const tones = {
  primary: "bg-amber-500 text-slate-950",
  secondary: "border border-slate-600 text-slate-200 hover:border-amber-500",
  danger: "border border-red-500/40 text-red-300 hover:border-red-400",
};

export function Button({
  tone = "primary",
  className = "",
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: keyof typeof tones }) {
  return (
    <button
      type={type}
      className={`rounded-lg px-3 py-2 text-sm font-semibold disabled:opacity-50 ${tones[tone]} ${className}`}
      {...props}
    />
  );
}

export function Notice({ tone = "error", children }: { tone?: "error" | "success"; children: ReactNode }) {
  return (
    <p
      role={tone === "error" ? "alert" : "status"}
      className={`rounded-lg border px-3 py-2 text-sm ${
        tone === "error"
          ? "border-red-500/30 bg-red-500/10 text-red-200"
          : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
      }`}
    >
      {children}
    </p>
  );
}

export function Stepper({ label, value, max, min = 0, onChange }: {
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
