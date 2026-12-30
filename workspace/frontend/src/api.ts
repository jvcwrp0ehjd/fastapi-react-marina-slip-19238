import type {
  ApiErrorBody,
  CatalogSummary,
  Health,
  Owner,
  Reservation,
  Slip,
  Statement,
} from "./types";

export class ApiClientError extends Error {
  status: number;
  code: string;

  constructor(status: number, body: ApiErrorBody) {
    super(body.detail || "Request failed with status " + status);
    this.status = status;
    this.code = body.code || "request_failed";
  }
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) {
    return {};
  }
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return { detail: text };
  }
}

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(path, {
    headers: { accept: "application/json" },
  });
  const body = (await readJson(response)) as T & ApiErrorBody;
  if (!response.ok) {
    throw new ApiClientError(response.status, body);
  }
  return body;
}

export async function apiPost<T>(path: string, payload: unknown): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    headers: {
      accept: "application/json",
      "content-type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  const body = (await readJson(response)) as T & ApiErrorBody;
  if (!response.ok) {
    throw new ApiClientError(response.status, body);
  }
  return body;
}

export function fetchHealth(): Promise<Health> {
  return apiGet<Health>("/health");
}

export async function fetchSlips(): Promise<Slip[]> {
  const body = await apiGet<{ slips: Slip[] }>("/slips");
  return body.slips ?? [];
}

export function fetchCatalogSummary(): Promise<CatalogSummary> {
  return apiGet<CatalogSummary>("/catalog/summary");
}

export function fetchOwner(ownerId: number): Promise<Owner> {
  return apiGet<Owner>("/owners/" + ownerId);
}

export function createReservation(
  payload: Record<string, unknown>,
): Promise<Reservation> {
  return apiPost<Reservation>("/reservations", payload);
}

export function cancelReservation(
  reservationId: number,
): Promise<Reservation> {
  return apiPost<Reservation>("/reservations/" + reservationId + "/cancel", {});
}

export function fetchStatement(
  ownerId: number,
  month: string,
): Promise<Statement> {
  return apiGet<Statement>(
    "/owners/" + ownerId + "/statement?month=" + encodeURIComponent(month),
  );
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiClientError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Something went wrong. Please try again.";
}
