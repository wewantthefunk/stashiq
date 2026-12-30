import type { BinDetail } from "../api/types";

const printedOn = new Date().toLocaleDateString();

export function BinInventoryPrintBlock({
  bin,
  pageBreakAfter = true,
}: {
  bin: BinDetail;
  pageBreakAfter?: boolean;
}) {
  // Returned gear shouldn't appear on a coach's issued list.
  const contents = bin.is_coach ? bin.contents.filter((c) => c.quantity > 0) : bin.contents;
  return (
    <section
      className={`bin-inventory-block text-black ${pageBreakAfter ? "bin-inventory-page-break" : ""}`}
    >
      <header className="border-b-2 border-black pb-2">
        {bin.is_coach ? (
          <p className="text-sm font-semibold">Issued equipment · {printedOn}</p>
        ) : (
          <p className="font-mono text-sm font-semibold">{bin.id}</p>
        )}
        <h1 className="text-xl font-bold">{bin.name}</h1>
        {bin.location_notes && (
          <p className="mt-1 text-sm text-slate-700">{bin.location_notes}</p>
        )}
      </header>

      {contents.length === 0 ? (
        <p className="mt-4 text-sm text-slate-600">{bin.is_coach ? "No equipment issued." : "No items counted in this bin."}</p>
      ) : (
        <table className="inventory-table mt-4 w-full border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-slate-400">
              <th className="py-2 pr-4 font-semibold">Item</th>
              <th className="py-2 pr-4 font-semibold">Category</th>
              <th className="py-2 text-right font-semibold tabular-nums">Qty</th>
            </tr>
          </thead>
          <tbody>
            {contents
              .slice()
              .sort((a, b) => a.item.name.localeCompare(b.item.name))
              .map((row) => (
                <tr key={row.item.id} className="border-b border-slate-200">
                  <td className="py-2 pr-4">{row.item.name}</td>
                  <td className="py-2 pr-4 text-slate-700">{row.item.category}</td>
                  <td className="py-2 text-right font-semibold tabular-nums">
                    {row.quantity}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      )}

      <p className="mt-4 text-[10px] text-slate-500">
        {contents.length} line item{contents.length === 1 ? "" : "s"} ·
        Printed from StashIQ
      </p>
    </section>
  );
}
