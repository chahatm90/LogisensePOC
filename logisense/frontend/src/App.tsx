import { useEffect, useState } from "react";
import { Badge, Dropdown, Option, Text, Title3 } from "@fluentui/react-components";
import { api, AppConfig } from "./api";
import Dashboard from "./components/Dashboard";
import IncidentDetail from "./components/IncidentDetail";

export type Role = "Operations" | "QA";

export default function App() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  // ?incident=INC-0001 opens an incident directly (handy for sharing a link)
  const [selected, setSelected] = useState<string | null>(
    () => new URLSearchParams(window.location.search).get("incident"));
  // Local stand-in for Entra ID app roles. In the cloud the role comes from the signed-in user.
  const [role, setRole] = useState<Role>("Operations");

  useEffect(() => { api.config().then(setConfig).catch(() => setConfig(null)); }, []);

  return (
    <div>
      <header style={{ display: "flex", alignItems: "center", gap: 16, padding: "12px 24px",
                       background: "#0f3d6e", color: "white" }}>
        <Title3 style={{ color: "white", cursor: "pointer" }} onClick={() => setSelected(null)}>LogiSense</Title3>
        <Text style={{ color: "#cfe0f3" }}>AI shipment incident management (POC)</Text>
        <div style={{ flex: 1 }} />
        {config && (
          <Badge appearance="filled" color={config.ai_mode === "azure" ? "success" : "warning"}>
            AI mode: {config.ai_mode}
          </Badge>
        )}
        <Text style={{ color: "#cfe0f3" }}>Signed in as</Text>
        <Dropdown value={role} selectedOptions={[role]} style={{ minWidth: 150 }}
                  onOptionSelect={(_, d) => setRole(d.optionValue as Role)}>
          <Option value="Operations">Operations</Option>
          <Option value="QA">QA</Option>
        </Dropdown>
      </header>
      <main style={{ padding: 24, maxWidth: 1280, margin: "0 auto" }}>
        {selected
          ? <IncidentDetail id={selected} role={role} onBack={() => setSelected(null)} />
          : <Dashboard onOpen={setSelected} />}
      </main>
    </div>
  );
}
