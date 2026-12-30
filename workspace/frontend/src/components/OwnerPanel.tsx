import { useState } from "react";
import { errorMessage, fetchOwner } from "../api";
import { formatMoney } from "../bookingLogic.js";
import type { Owner } from "../types";
import AlertBanner from "./AlertBanner";

export default function OwnerPanel() {
  const [ownerId, setOwnerId] = useState("1");
  const [owner, setOwner] = useState<Owner | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function lookup() {
    setLoading(true);
    setError("");
    try {
      const found = await fetchOwner(Number(ownerId));
      setOwner(found);
    } catch (caught) {
      setOwner(null);
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel" aria-label="Harbor credit balance">
      <h2>Harbor credit balance</h2>
      <p>Look up an owner account to see the current credit balance.</p>
      <div className="inline-form">
        <label>
          Owner id
          <input
            type="number"
            min="1"
            value={ownerId}
            onChange={(event) => setOwnerId(event.target.value)}
          />
        </label>
        <button type="button" className="primary" onClick={lookup}>
          {loading ? "Looking up" : "Look up"}
        </button>
      </div>
      <AlertBanner kind="error" message={error} />
      {owner && (
        <p className="owner-balance">
          {owner.display_name} holds {formatMoney(owner.balance_cents)} harbor
          credits.
        </p>
      )}
    </section>
  );
}
