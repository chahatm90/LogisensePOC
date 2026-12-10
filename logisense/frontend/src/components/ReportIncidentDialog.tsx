import { useState } from "react";
import {
  Button, Dialog, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, DialogTrigger,
  Dropdown, Field, Input, MessageBar, MessageBarBody, Option, Textarea,
} from "@fluentui/react-components";
import { api, Shipment } from "../api";

const TYPES = ["Package damage", "Shipment delay", "Temperature excursion", "Other"];

export default function ReportIncidentDialog({ shipments, onCreated }:
  { shipments: Shipment[]; onCreated: (incidentId: string) => void }) {
  const [open, setOpen] = useState(false);
  const [shipmentId, setShipmentId] = useState("");
  const [type, setType] = useState(TYPES[0]);
  const [description, setDescription] = useState("");
  const [reporter, setReporter] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true); setError("");
    try {
      const inc = await api.reportIncident({ shipment_id: shipmentId, type, description, reported_by: reporter });
      setOpen(false); setShipmentId(""); setDescription("");
      onCreated(inc.id);
    } catch (e) { setError(String(e)); } finally { setSaving(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => { setOpen(d.open); setError(""); }}>
      <DialogTrigger disableButtonEnhancement><Button appearance="primary">Report incident</Button></DialogTrigger>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Report an incident</DialogTitle>
          <DialogContent style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
            <Field label="Shipment" required>
              <Dropdown placeholder="Select a shipment" value={shipmentId} selectedOptions={shipmentId ? [shipmentId] : []}
                        onOptionSelect={(_, d) => setShipmentId(d.optionValue ?? "")}>
                {shipments.map((s) => (
                  <Option key={s.id} value={s.id} text={s.id}>{s.id} · {s.origin} → {s.destination}</Option>
                ))}
              </Dropdown>
            </Field>
            <Field label="Incident type" required>
              <Dropdown value={type} selectedOptions={[type]} onOptionSelect={(_, d) => setType(d.optionValue ?? TYPES[0])}>
                {TYPES.map((t) => <Option key={t} value={t}>{t}</Option>)}
              </Dropdown>
            </Field>
            <Field label="What happened?" required hint="e.g. Box arrived with a crushed corner at Milan warehouse">
              <Textarea value={description} onChange={(_, d) => setDescription(d.value)} rows={3} />
            </Field>
            <Field label="Your name" required><Input value={reporter} onChange={(_, d) => setReporter(d.value)} /></Field>
          </DialogContent>
          <DialogActions>
            <DialogTrigger disableButtonEnhancement><Button>Cancel</Button></DialogTrigger>
            <Button appearance="primary" disabled={!shipmentId || !description.trim() || !reporter.trim() || saving}
                    onClick={save}>{saving ? "Saving..." : "Create incident"}</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
