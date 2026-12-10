// Thin API client for the FastAPI backend.
const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export interface Shipment {
  id: string; product: string; origin: string; destination: string; carrier: string;
  temp_min: number; temp_max: number; status: string; last_temp: number | null; last_reading_at: string | null;
}
export interface EvidenceItem { id: number; kind: string; filename: string; created_at: string; result: Record<string, any>; }
export interface Report {
  id: number; incident_id: string; content_md: string; severity: string; sop_refs: string[]; generated_by: string;
  status: string; reviewer: string | null; review_comment: string | null; created_at: string; reviewed_at: string | null;
}
export interface Incident {
  id: string; shipment_id: string; type: string; status: string; max_temp: number | null;
  source: string; reported_by: string | null; description: string | null;
  first_breach_at: string | null; last_breach_at: string | null; created_at: string; evidence_count: number;
  evidence?: EvidenceItem[]; report?: Report | null; shipment?: Shipment;
}
export interface Reading { temperature: number; recorded_at: string; }
export interface AppConfig {
  ai_mode: string; storage_mode: string; temp_min: number; temp_max: number; incident_types: string[];
}
export interface NewShipment {
  id: string; product: string; origin: string; destination: string; carrier: string; temp_min: number; temp_max: number;
}
export interface NewIncident { shipment_id: string; type: string; description: string; reported_by: string; }

const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* ignore */ }
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  config: () => request<AppConfig>("/api/config"),
  shipments: () => request<Shipment[]>("/api/shipments"),
  createShipment: (body: NewShipment) => request<Shipment>("/api/shipments", json(body)),
  reportIncident: (body: NewIncident) => request<Incident>("/api/incidents", json(body)),
  readings: (id: string) => request<Reading[]>(`/api/shipments/${id}/readings`),
  incidents: () => request<Incident[]>("/api/incidents"),
  incident: (id: string) => request<Incident>(`/api/incidents/${id}`),
  uploadEvidence: (id: string, kind: string, file: File) => {
    const form = new FormData();
    form.append("kind", kind);
    form.append("file", file);
    return request<EvidenceItem>(`/api/incidents/${id}/evidence`, { method: "POST", body: form });
  },
  investigate: (id: string) => request<Report>(`/api/incidents/${id}/investigate`, { method: "POST" }),
  review: (reportId: number, decision: "approve" | "reject", reviewer: string, comment: string) =>
    request<Report>(`/api/reports/${reportId}/review`, json({ decision, reviewer, comment })),
};

export const fmtTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString([], { dateStyle: "short", timeStyle: "short" }) : "-";
