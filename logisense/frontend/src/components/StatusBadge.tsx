import { Badge } from "@fluentui/react-components";

const COLORS: Record<string, "danger" | "warning" | "informative" | "success" | "important" | "subtle"> = {
  "Open": "danger",
  "Evidence uploaded": "warning",
  "Under investigation": "informative",
  "Draft ready": "important",
  "Approved": "success",
  "Rejected": "subtle",
  "Draft": "important",
  "High": "danger",
  "Medium": "warning",
  "Low": "success",
};

export default function StatusBadge({ value }: { value: string }) {
  return <Badge appearance="tint" color={COLORS[value] ?? "informative"}>{value}</Badge>;
}
