import type { ButtonHTMLAttributes, ReactNode } from "react";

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
