type DockFilterProps = {
  docks: string[];
  selectedDock: string;
  minPower: number;
  onDockChange: (dock: string) => void;
  onMinPowerChange: (power: number) => void;
};

export default function DockFilter({
  docks,
  selectedDock,
  minPower,
  onDockChange,
  onMinPowerChange,
}: DockFilterProps) {
  return (
    <div className="filter-bar">
      <div className="dock-tabs" role="tablist" aria-label="Filter by dock">
        <button
          type="button"
          className={selectedDock === "" ? "dock-tab active" : "dock-tab"}
          onClick={() => onDockChange("")}
        >
          All docks
        </button>
        {docks.map((dock) => (
          <button
            key={dock}
            type="button"
            className={selectedDock === dock ? "dock-tab active" : "dock-tab"}
            onClick={() => onDockChange(dock)}
          >
            Dock {dock}
          </button>
        ))}
      </div>
      <label className="power-filter">
        Shore power
        <select
          value={minPower}
          onChange={(event) => onMinPowerChange(Number(event.target.value))}
        >
          <option value={0}>Any</option>
          <option value={30}>30A or more</option>
          <option value={50}>50A only</option>
        </select>
      </label>
    </div>
  );
}
