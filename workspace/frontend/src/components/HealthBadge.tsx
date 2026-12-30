import type { Health } from "../types";

type HealthBadgeProps = {
  health: Health | null;
  loading: boolean;
};

export default function HealthBadge({ health, loading }: HealthBadgeProps) {
  if (loading) {
    return <span className="health-badge">Checking harbor systems</span>;
  }
  if (!health) {
    return <span className="health-badge health-down">Catalog offline</span>;
  }
  return (
    <span className="health-badge health-ok">
      {health.slips} slips in the catalog
    </span>
  );
}
