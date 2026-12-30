import type { Slip } from "../types";
import SlipCard from "./SlipCard";

type SlipGridProps = {
  slips: Slip[];
  selectedSlipId: number | null;
  fitBySlipId: Record<number, boolean> | null;
  onSelect: (slip: Slip) => void;
};

export default function SlipGrid({
  slips,
  selectedSlipId,
  fitBySlipId,
  onSelect,
}: SlipGridProps) {
  if (slips.length === 0) {
    return (
      <p className="empty-state">
        No slips match those filters. Try another dock or power level.
      </p>
    );
  }
  return (
    <div className="slip-grid">
      {slips.map((slip) => (
        <SlipCard
          key={slip.id}
          slip={slip}
          selected={slip.id === selectedSlipId}
          fits={fitBySlipId ? Boolean(fitBySlipId[slip.id]) : null}
          onSelect={onSelect}
        />
      ))}
    </div>
  );
}
