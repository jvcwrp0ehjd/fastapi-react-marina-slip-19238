import { formatDimensions, formatPower } from "../format";
import type { Slip } from "../types";

type SlipCardProps = {
  slip: Slip;
  selected: boolean;
  fits: boolean | null;
  onSelect: (slip: Slip) => void;
};

export default function SlipCard({
  slip,
  selected,
  fits,
  onSelect,
}: SlipCardProps) {
  const classes = ["slip-card"];
  if (selected) {
    classes.push("selected");
  }
  if (fits === false) {
    classes.push("unfit");
  }
  return (
    <button
      type="button"
      className={classes.join(" ")}
      onClick={() => onSelect(slip)}
      aria-pressed={selected}
    >
      <span className="slip-code">{slip.code}</span>
      <span className="slip-dock">Dock {slip.dock}</span>
      <span>
        {formatDimensions(slip.max_length_m, slip.max_beam_m, slip.max_draft_m)}
      </span>
      <span>{formatPower(slip.power_amps)}</span>
      {fits === true && <span className="fit-tag">Fits your vessel</span>}
      {fits === false && <span className="fit-tag unfit-tag">Too small</span>}
      {slip.amenities && slip.amenities.length > 0 && (
        <span className="amenity-list">{slip.amenities.join(", ")}</span>
      )}
    </button>
  );
}
