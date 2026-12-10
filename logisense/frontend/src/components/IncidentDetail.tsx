import { useEffect, useState } from "react";
import {
  Button, Card, Field, Input, Spinner, Text, Textarea, Title3, MessageBar, MessageBarBody,
} from "@fluentui/react-components";
import { api, fmtTime, Incident, Reading } from "../api";
import type { Role } from "../App";
import Markdown from "./Markdown";
import StatusBadge from "./StatusBadge";

const KINDS = [
  { kind: "invoice", label: "Carrier invoice / airway bill", accept: ".pdf,.txt", tool: "Content Understanding" },
  { kind: "email", label: "Carrier email", accept: ".txt,.eml,.pdf", tool: "Azure Language" },
  { kind: "voice", label: "Driver voice note", accept: ".wav,.txt", tool: "Azure Speech" },
  { kind: "photo", label: "Package photo", accept: ".png,.jpg,.jpeg", tool: "gpt-5-mini vision" },
];

function TempChart({ readings, min, max }: { readings: Reading[]; min: number; max: number }) {
  if (readings.length < 2) return <Text>Not enough readings yet.</Text>;
  const W = 760, H = 180, P = 30;
  const temps = readings.map((r) => r.temperature);
  const lo = Math.min(min - 1, ...temps), hi = Math.max(max + 1, ...temps);
  const x = (i: number) => P + (i / (readings.length - 1)) * (W - 2 * P);
  const y = (t: number) => H - P - ((t - lo) / (hi - lo)) * (H - 2 * P);
  const path = readings.map((r, i) => `${i ? "L" : "M"}${x(i)},${y(r.temperature)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W }}>
      <rect x={P} y={y(max)} width={W - 2 * P} height={y(min) - y(max)} fill="#e6f4ea" />
      <text x={P + 4} y={y(max) - 4} fontSize="11" fill="#5b6472">{max} °C</text>
      <text x={P + 4} y={y(min) + 12} fontSize="11" fill="#5b6472">{min} °C</text>
      <path d={path} fill="none" stroke="#0f6cbd" strokeWidth="2" />
      {readings.map((r, i) => (r.temperature > max || r.temperature < min) &&
        <circle key={i} cx={x(i)} cy={y(r.temperature)} r="3.5" fill="#c50f1f" />)}
    </svg>
  );
}

function EvidenceSummary({ kind, result }: { kind: string; result: Record<string, any> }) {
  if (result.error) return <Text style={{ color: "#c50f1f" }}>AI error: {result.error}</Text>;
  if (kind === "invoice") {
    const f = result.fields ?? {};
    return <Text>Shipment <b>{f.shipment_id}</b> · {f.carrier} · {f.origin} → {f.destination} · range {f.temperature_range} · cost {f.total_cost ?? "-"}</Text>;
  }
  if (kind === "email") {
    return <div><Text>Sentiment <b>{result.sentiment}</b> · key phrases: {(result.key_phrases ?? []).join(", ") || "-"} · PII hidden: {(result.pii_categories ?? []).join(", ") || "none"}</Text></div>;
  }
  if (kind === "voice") return <Text>Transcript: “{result.transcript}”</Text>;
  if (kind === "photo") return <Text>{result.description}</Text>;
  return <Text>{JSON.stringify(result)}</Text>;
}

export default function IncidentDetail({ id, role, onBack }: { id: string; role: Role; onBack: () => void }) {
  const [inc, setInc] = useState<Incident | null>(null);
  const [readings, setReadings] = useState<Reading[]>([]);
  const [files, setFiles] = useState<Record<string, File | undefined>>({});
  const [busy, setBusy] = useState<string>("");
  const [error, setError] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [comment, setComment] = useState("");

  const load = async () => {
    const data = await api.incident(id);
    setInc(data);
    setReadings(await api.readings(data.shipment_id));
  };
  useEffect(() => { load().catch((e) => setError(String(e))); }, [id]);

  const run = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(label); setError("");
    try { await fn(); await load(); } catch (e) { setError(String(e)); } finally { setBusy(""); }
  };

  if (!inc) return error ? <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar> : <Spinner />;
  const s = inc.shipment!;
  const closed = ["Approved", "Rejected"].includes(inc.status);
  const report = inc.report;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <Button onClick={onBack}>← Back</Button>
        <Title3>{inc.id} · {inc.type}</Title3>
        <StatusBadge value={inc.status} />
      </div>
      {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}

      <Card>
        <Text weight="semibold">Shipment {s.id} · {s.product}</Text>
        <Text>{s.origin} → {s.destination} · {s.carrier} · allowed {s.temp_min}–{s.temp_max} °C
          {inc.max_temp !== null && ` · highest ${inc.max_temp.toFixed(1)} °C`}</Text>
        {inc.source === "Manual" ? (
          <Text>Reported by <b>{inc.reported_by}</b> on {fmtTime(inc.created_at)}: “{inc.description}”</Text>
        ) : (
          <Text size={200}>Raised by the rule engine · out of range from {fmtTime(inc.first_breach_at)} to {fmtTime(inc.last_breach_at)}</Text>
        )}
        <TempChart readings={readings} min={s.temp_min} max={s.temp_max} />
      </Card>

      <Card>
        <Title3>1. Evidence</Title3>
        <Text size={200}>Each file is stored, then analysed by its AI service.</Text>
        {KINDS.map(({ kind, label, accept, tool }) => {
          const items = (inc.evidence ?? []).filter((e) => e.kind === kind);
          return (
            <div key={kind} style={{ borderTop: "1px solid #eee", paddingTop: 10, display: "flex", flexDirection: "column", gap: 6 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <Text weight="semibold" style={{ width: 220 }}>{label}</Text>
                <Text size={200} style={{ color: "#5b6472", width: 170 }}>→ {tool}</Text>
                <input type="file" accept={accept} disabled={closed}
                       onChange={(e) => setFiles({ ...files, [kind]: e.target.files?.[0] })} />
                <Button size="small" disabled={!files[kind] || !!busy || closed}
                        onClick={() => run(kind, () => api.uploadEvidence(inc.id, kind, files[kind]!))}>
                  {busy === kind ? "Analysing..." : "Upload & analyse"}
                </Button>
              </div>
              {items.map((e) => (
                <div key={e.id} style={{ background: "#f7f8fa", padding: 8, borderRadius: 6 }}>
                  <Text size={200} style={{ color: "#5b6472" }}>{e.filename} · {e.result.engine}</Text><br />
                  <EvidenceSummary kind={kind} result={e.result} />
                </div>
              ))}
            </div>
          );
        })}
      </Card>

      <Card>
        <Title3>2. AI investigation</Title3>
        <Text size={200}>The agent reads the incident, readings and evidence through backend tools, then searches the SOPs.</Text>
        <div>
          <Button appearance="primary" disabled={!!busy || closed} onClick={() => run("investigate", () => api.investigate(inc.id))}>
            {busy === "investigate" ? "Investigating..." : report ? "Re-run investigation" : "Run AI investigation"}
          </Button>
        </div>
        {report && (
          <div style={{ borderTop: "1px solid #eee", paddingTop: 8 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <Text weight="semibold">Draft report #{report.id}</Text>
              <StatusBadge value={report.severity} /><StatusBadge value={report.status} />
              <Text size={200} style={{ color: "#5b6472" }}>by {report.generated_by} · {fmtTime(report.created_at)}</Text>
            </div>
            <Markdown text={report.content_md} />
          </div>
        )}
      </Card>

      {report && (
        <Card>
          <Title3>3. QA review</Title3>
          {report.status !== "Draft" ? (
            <Text>{report.status} by <b>{report.reviewer}</b> on {fmtTime(report.reviewed_at)}{report.review_comment ? ` – “${report.review_comment}”` : ""}</Text>
          ) : role !== "QA" ? (
            <Text>Waiting for QA approval. Switch the role to <b>QA</b> (top right) to review.</Text>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 520 }}>
              <Field label="Reviewer name" required><Input value={reviewer} onChange={(_, d) => setReviewer(d.value)} /></Field>
              <Field label="Comment"><Textarea value={comment} onChange={(_, d) => setComment(d.value)} /></Field>
              <div style={{ display: "flex", gap: 8 }}>
                <Button appearance="primary" disabled={!reviewer || !!busy}
                        onClick={() => run("review", () => api.review(report.id, "approve", reviewer, comment))}>Approve</Button>
                <Button disabled={!reviewer || !!busy}
                        onClick={() => run("review", () => api.review(report.id, "reject", reviewer, comment))}>Reject</Button>
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
