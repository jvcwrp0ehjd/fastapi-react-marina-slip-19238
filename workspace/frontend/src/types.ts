export type Slip = {
  id: number;
  code: string;
  dock: string;
  max_length_m: number;
  max_beam_m: number;
  max_draft_m: number;
  power_amps: number;
  amenities?: string[];
};

export type DockSummary = {
  code: string;
  display_name: string;
  description: string;
  walk_minutes: number;
  slip_count: number;
};

export type CatalogSummary = {
  docks: DockSummary[];
  slip_count: number;
  power_counts: Record<string, number>;
  amenity_counts?: Record<string, number>;
  longest_slip_m: number;
};

export type Owner = {
  id: number;
  display_name: string;
  balance: string;
  balance_cents: number;
};

export type Health = {
  status: string;
  slips: number;
};

export type Reservation = {
  id: number;
  slip_id: number;
  owner_id: number;
  vessel_name: string;
  vessel_length_m: number;
  vessel_beam_m: number;
  vessel_draft_m: number;
  power_amps: number;
  arrive_at: string;
  depart_at: string;
  nights: number;
  dockage_fee: string;
  shore_power_fee: string;
  total: string;
  total_cents: number;
  status: string;
  balance_after?: string;
  late_cancel?: boolean;
  late_cancel_fee?: string;
  refund?: string;
};

export type LedgerEntry = {
  id: number;
  reservation_id: number | null;
  kind: string;
  amount: string;
  amount_cents: number;
  balance_after: string;
  created_at: string;
  memo: string;
};

export type Statement = {
  owner_id: number;
  month: string;
  entries: LedgerEntry[];
  totals_by_kind_cents: Record<string, number>;
  month_total: string;
  month_total_cents: number;
  balance: string;
  balance_cents: number;
  ledger_matches_balance: boolean;
};

export type ApiErrorBody = {
  detail?: string;
  code?: string;
};
