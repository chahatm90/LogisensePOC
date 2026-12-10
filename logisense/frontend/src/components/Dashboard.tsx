import { useEffect, useState } from "react";
import {
  Button, Card, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text, Title3,
} from "@fluentui/react-components";
import { api, fmtTime, Incident, Shipment } from "../api";
import NewShipmentDialog from "./NewShipmentDialog";
import ReportIncidentDialog from "./ReportIncidentDialog";
import StatusBadge from "./StatusBadge";

function Kpi({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <Card style={{ flex: 1, padding: 16 }}>
      <Text size={300} style={{ color: "#555" }}>{label}</Text>
      <Text size={800} weight="semibold" style={{ color: tone }}>{value}</Text>
    </Card>
  );
}

export default function Dashboard({ onOpen }: { onOpen: (id: string) => void }) {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [error, setError] = useState("");

  const load = () =>
    Promise.all([api.incidents(), api.shipments()])
      .then(([i, s]) => { setIncidents(i); setShipments(s); setError(""); })
      .catch((e) => setError(String(e)));

  useEffect(() => {
    load();
    const t = setInterval(load, 5000); // poll so new incidents appear automatically
    return () => clearInterval(t);
  }, []);

  const open = incidents.filter((i) => !["Approved", "Rejected"].includes(i.status)).length;
  const awaitingQa = incidents.filter((i) => i.status === "Draft ready").length;
  const inRange = shipments.filter((s) => s.last_temp !== null && s.last_temp >= s.temp_min && s.last_temp <= s.temp_max).length;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {error && <Card style={{ background: "#fde7e9" }}>Backend not reachable: {error}</Card>}
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
        <NewShipmentDialog onCreated={load} />
        <ReportIncidentDialog shipments={shipments} onCreated={onOpen} />
      </div>
      <div style={{ display: "flex", gap: 16 }}>
        <Kpi label="Open incidents" value={open} tone={open ? "#c50f1f" : undefined} />
        <Kpi label="Awaiting QA approval" value={awaitingQa} />
        <Kpi label="Shipments in range now" value={inRange} />
        <Kpi label="Total shipments" value={shipments.length} />
      </div>

      <Card>
        <Title3>Incidents</Title3>
        {incidents.length === 0 ? (
          <Text>No incidents yet. Incidents are raised automatically when a temperature reading goes out of range
            (run <code>python simulator.py</code>), or manually with <b>Report incident</b>.</Text>
        ) : (
          <Table size="small">
            <TableHeader><TableRow>
              <TableHeaderCell>Incident</TableHeaderCell><TableHeaderCell>Shipment</TableHeaderCell>
              <TableHeaderCell>Type</TableHeaderCell><TableHeaderCell>Raised by</TableHeaderCell>
              <TableHeaderCell>Max temp</TableHeaderCell>
              <TableHeaderCell>Created</TableHeaderCell><TableHeaderCell>Evidence</TableHeaderCell>
              <TableHeaderCell>Status</TableHeaderCell><TableHeaderCell />
            </TableRow></TableHeader>
            <TableBody>
              {incidents.map((i) => (
                <TableRow key={i.id}>
                  <TableCell><b>{i.id}</b></TableCell>
                  <TableCell>{i.shipment_id}</TableCell>
                  <TableCell>{i.type}</TableCell>
                  <TableCell>{i.source === "Manual" ? i.reported_by : "Rule engine"}</TableCell>
                  <TableCell>{i.max_temp !== null ? `${i.max_temp.toFixed(1)} °C` : "-"}</TableCell>
                  <TableCell>{fmtTime(i.created_at)}</TableCell>
                  <TableCell>{i.evidence_count}</TableCell>
                  <TableCell><StatusBadge value={i.status} /></TableCell>
                  <TableCell><Button size="small" appearance="primary" onClick={() => onOpen(i.id)}>Open</Button></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <Card>
        <Title3>Shipments</Title3>
        <Table size="small">
          <TableHeader><TableRow>
            <TableHeaderCell>Shipment</TableHeaderCell><TableHeaderCell>Product</TableHeaderCell>
            <TableHeaderCell>Route</TableHeaderCell><TableHeaderCell>Carrier</TableHeaderCell>
            <TableHeaderCell>Allowed</TableHeaderCell><TableHeaderCell>Last reading</TableHeaderCell>
            <TableHeaderCell>Status</TableHeaderCell>
          </TableRow></TableHeader>
          <TableBody>
            {shipments.map((s) => {
              const out = s.last_temp !== null && (s.last_temp < s.temp_min || s.last_temp > s.temp_max);
              return (
                <TableRow key={s.id}>
                  <TableCell><b>{s.id}</b></TableCell>
                  <TableCell>{s.product}</TableCell>
                  <TableCell>{s.origin} → {s.destination}</TableCell>
                  <TableCell>{s.carrier}</TableCell>
                  <TableCell>{s.temp_min}–{s.temp_max} °C</TableCell>
                  <TableCell style={{ color: out ? "#c50f1f" : undefined, fontWeight: out ? 600 : undefined }}>
                    {s.last_temp !== null ? `${s.last_temp.toFixed(1)} °C at ${fmtTime(s.last_reading_at)}` : "-"}
                  </TableCell>
                  <TableCell>{s.status}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Card>
    </div>
  );
}
