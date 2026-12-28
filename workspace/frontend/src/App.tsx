import { useEffect, useState } from "react";

type Slip = {
  id: number;
  code: string;
  dock: string;
  max_length_m: number;
  max_beam_m: number;
  max_draft_m: number;
  power_amps: number;
};

export default function App() {
  const [slips, setSlips] = useState<Slip[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("/slips")
      .then((r) => r.json())
      .then((data) => setSlips(data.slips ?? []))
      .catch(() => setError("Could not load the slip catalog."));
  }, []);

  return (
    <main>
      <h1>Community Marina</h1>
      <p>Wet slip and shore power catalog. Online booking is not available yet.</p>
      {error && <p className="alert-error">{error}</p>}
      <div className="slip-grid">
        {slips.map((slip) => (
          <div key={slip.id} className="slip-card">
            <strong>{slip.code}</strong>
            <div>Dock {slip.dock}</div>
            <div>
              Up to {slip.max_length_m} m x {slip.max_beam_m} m, draft {slip.max_draft_m} m
            </div>
            <div>{slip.power_amps > 0 ? slip.power_amps + "A shore power" : "No shore power"}</div>
          </div>
        ))}
      </div>
    </main>
  );
}
