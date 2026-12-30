import { useEffect, useMemo, useState } from "react";
import {
  errorMessage,
  fetchCatalogSummary,
  fetchHealth,
  fetchSlips,
} from "./api";
import AlertBanner from "./components/AlertBanner";
import CatalogSummary from "./components/CatalogSummary";
import DockFilter from "./components/DockFilter";
import HealthBadge from "./components/HealthBadge";
import OwnerPanel from "./components/OwnerPanel";
import SlipGrid from "./components/SlipGrid";
import type {
  CatalogSummary as Summary,
  Health,
  Slip,
} from "./types";

export default function App() {
  const [slips, setSlips] = useState<Slip[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [selectedSlip, setSelectedSlip] = useState<Slip | null>(null);
  const [selectedDock, setSelectedDock] = useState("");
  const [minPower, setMinPower] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [slipList, catalogSummary, healthBody] = await Promise.all([
          fetchSlips(),
          fetchCatalogSummary(),
          fetchHealth(),
        ]);
        if (cancelled) {
          return;
        }
        setSlips(slipList);
        setSummary(catalogSummary);
        setHealth(healthBody);
        setSelectedSlip(slipList[0] ?? null);
      } catch (caught) {
        if (!cancelled) {
          setError(errorMessage(caught));
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  const docks = useMemo(
    () => Array.from(new Set(slips.map((slip) => slip.dock))).sort(),
    [slips],
  );

  const visibleSlips = useMemo(
    () =>
      slips.filter((slip) => {
        if (selectedDock && slip.dock !== selectedDock) {
          return false;
        }
        return slip.power_amps >= minPower;
      }),
    [slips, selectedDock, minPower],
  );

  return (
    <main>
      <header className="page-header">
        <div>
          <h1>Community Marina</h1>
          <p>
            Wet slip and shore power catalog. Online booking is not available
            yet.
          </p>
        </div>
        <HealthBadge health={health} loading={loading} />
      </header>
      <AlertBanner kind="error" message={error} />
      <CatalogSummary summary={summary} />
      <section className="panel" aria-label="Slip catalog">
        <h2>Slip map</h2>
        <DockFilter
          docks={docks}
          selectedDock={selectedDock}
          minPower={minPower}
          onDockChange={setSelectedDock}
          onMinPowerChange={setMinPower}
        />
        {loading ? (
          <p className="empty-state">Loading the slip catalog.</p>
        ) : (
          <SlipGrid
            slips={visibleSlips}
            selectedSlipId={selectedSlip ? selectedSlip.id : null}
            fitBySlipId={null}
            onSelect={setSelectedSlip}
          />
        )}
        {selectedSlip && (
          <p className="selected-note">
            Selected slip {selectedSlip.code} on dock {selectedSlip.dock}.
          </p>
        )}
      </section>
      <OwnerPanel />
    </main>
  );
}
