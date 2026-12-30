import { formatMetres } from "../format";
import type { CatalogSummary as Summary } from "../types";

type CatalogSummaryProps = {
  summary: Summary | null;
};

export default function CatalogSummary({ summary }: CatalogSummaryProps) {
  if (!summary) {
    return null;
  }
  return (
    <section className="panel summary-panel" aria-label="Harbor summary">
      <h2>Harbor at a glance</h2>
      <p>
        {summary.slip_count} wet slips across {summary.docks.length} docks.
        The longest berth takes {formatMetres(summary.longest_slip_m)}.
      </p>
      <div className="dock-summary-grid">
        {summary.docks.map((dock) => (
          <article key={dock.code} className="dock-summary">
            <h3>{dock.display_name}</h3>
            <p>{dock.description}</p>
            <p className="dock-meta">
              {dock.slip_count} slips, {dock.walk_minutes} minute walk to the
              office
            </p>
          </article>
        ))}
      </div>
      {summary.amenity_counts && (
        <p className="amenity-summary">
          Amenities across the harbor:{" "}
          {Object.entries(summary.amenity_counts)
            .sort((a, b) => b[1] - a[1])
            .slice(0, 5)
            .map(([name, count]) => name + " (" + count + ")")
            .join(", ")}
          .
        </p>
      )}
    </section>
  );
}
