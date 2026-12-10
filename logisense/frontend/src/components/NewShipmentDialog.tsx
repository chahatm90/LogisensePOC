import { useState } from "react";
import {
  Button, Dialog, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, DialogTrigger,
  Field, Input, MessageBar, MessageBarBody,
} from "@fluentui/react-components";
import { api, NewShipment } from "../api";

const EMPTY: NewShipment = { id: "", product: "", origin: "", destination: "", carrier: "", temp_min: 2, temp_max: 8 };

export default function NewShipmentDialog({ onCreated }: { onCreated: () => void }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<NewShipment>(EMPTY);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const set = (key: keyof NewShipment) => (_: unknown, d: { value: string }) =>
    setForm({ ...form, [key]: key.startsWith("temp_") ? Number(d.value) : d.value });

  const valid = form.id && form.product && form.origin && form.destination && form.carrier && form.temp_min < form.temp_max;

  const save = async () => {
    setSaving(true); setError("");
    try {
      await api.createShipment(form);
      setOpen(false); setForm(EMPTY); onCreated();
    } catch (e) { setError(String(e)); } finally { setSaving(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => { setOpen(d.open); setError(""); }}>
      <DialogTrigger disableButtonEnhancement><Button>+ New shipment</Button></DialogTrigger>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>New shipment</DialogTitle>
          <DialogContent style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
            <Field label="Shipment ID" hint="Format SHP-1050" required><Input value={form.id} onChange={set("id")} /></Field>
            <Field label="Product" required><Input value={form.product} onChange={set("product")} /></Field>
            <div style={{ display: "flex", gap: 10 }}>
              <Field label="Origin" required style={{ flex: 1 }}><Input value={form.origin} onChange={set("origin")} /></Field>
              <Field label="Destination" required style={{ flex: 1 }}><Input value={form.destination} onChange={set("destination")} /></Field>
            </div>
            <Field label="Carrier" required><Input value={form.carrier} onChange={set("carrier")} /></Field>
            <div style={{ display: "flex", gap: 10 }}>
              <Field label="Min temp (°C)" style={{ flex: 1 }}>
                <Input type="number" value={String(form.temp_min)} onChange={set("temp_min")} />
              </Field>
              <Field label="Max temp (°C)" style={{ flex: 1 }}
                     validationMessage={form.temp_min >= form.temp_max ? "Must be higher than min" : undefined}>
                <Input type="number" value={String(form.temp_max)} onChange={set("temp_max")} />
              </Field>
            </div>
          </DialogContent>
          <DialogActions>
            <DialogTrigger disableButtonEnhancement><Button>Cancel</Button></DialogTrigger>
            <Button appearance="primary" disabled={!valid || saving} onClick={save}>{saving ? "Saving..." : "Create"}</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
