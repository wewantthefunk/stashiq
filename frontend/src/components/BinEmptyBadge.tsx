export function BinEmptyBadge({ className = "" }: { className?: string }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-md border border-dashed border-slate-600 bg-slate-950/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500 ${className}`}
      title="No equipment assigned to this bin"
    >
      Empty
    </span>
  );
}