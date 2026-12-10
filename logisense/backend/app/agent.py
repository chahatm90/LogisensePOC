"""Incident investigation agent (diagram steps 6-7).

The agent never touches the database directly. It calls *tools*; this backend
executes them and returns the data (function calling).

AI_MODE=mock  -> a deterministic rule-based "agent" that calls the same tools
AI_MODE=azure -> gpt-5-mini with function calling (local phase). In the cloud
                 phase the same tools are registered on a Foundry Agent.
"""
import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Incident, Reading, Shipment
from .rules import minutes_out_of_range
from .sop_search import search_sops

SYSTEM_PROMPT = """You are LogiSense, an investigator for a pharmaceutical cold-chain logistics team.
Investigate the incident using ONLY the tools provided and the SOP sections they return.
Always call get_incident_details, get_temperature_readings and get_evidence_results first,
then search_sops for the relevant procedure. Never invent facts or SOP rules.
Do not include personal data (names, phone numbers, emails) in the report.

Write the report in Markdown with exactly these headings:
## Summary
## What happened
## Likely root cause
## Severity
(one line: "Severity: Low", "Severity: Medium" or "Severity: High", then one sentence why)
## Next steps (per SOP)
## SOP references
End with: _Draft - requires QA approval before it is final._"""


# ---------------------------------------------------------------- tools
def tool_get_incident_details(db: Session, incident_id: str) -> dict:
    inc = db.get(Incident, incident_id)
    if not inc:
        return {"error": "incident not found"}
    s = inc.shipment
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {"incident_id": inc.id, "type": inc.type, "status": inc.status, "source": inc.source,
            "reported_by": inc.reported_by, "description": inc.description, "max_temp_c": inc.max_temp,
            "first_breach_at": iso(inc.first_breach_at), "last_breach_at": iso(inc.last_breach_at),
            "shipment": {"id": s.id, "product": s.product, "origin": s.origin, "destination": s.destination,
                         "carrier": s.carrier, "allowed_range_c": [s.temp_min, s.temp_max]}}


def tool_get_temperature_readings(db: Session, shipment_id: str) -> dict:
    rows = db.scalars(select(Reading).where(Reading.shipment_id == shipment_id).order_by(Reading.recorded_at)).all()
    s = db.get(Shipment, shipment_id)
    if not s:
        return {"error": "shipment not found"}
    return {"shipment_id": shipment_id,
            "allowed_range_c": [s.temp_min, s.temp_max],
            "minutes_out_of_range": minutes_out_of_range(rows, s.temp_min, s.temp_max),
            "count": len(rows),
            "readings": [{"at": r.recorded_at.isoformat(timespec="minutes"), "temp_c": r.temperature} for r in rows[-40:]]}


def tool_get_evidence_results(db: Session, incident_id: str) -> dict:
    inc = db.get(Incident, incident_id)
    if not inc:
        return {"error": "incident not found"}
    items = []
    for e in inc.evidence:
        result = json.loads(e.result_json or "{}")
        items.append({"kind": e.kind, "file": e.filename, "result": result})
    return {"incident_id": incident_id, "evidence": items}


def tool_search_sops(query: str) -> dict:
    return {"query": query, "results": search_sops(query)}


TOOLS = [
    {"type": "function", "function": {
        "name": "get_incident_details", "description": "Incident and shipment details.",
        "parameters": {"type": "object", "properties": {"incident_id": {"type": "string"}}, "required": ["incident_id"]}}},
    {"type": "function", "function": {
        "name": "get_temperature_readings", "description": "Temperature readings and minutes outside the allowed range.",
        "parameters": {"type": "object", "properties": {"shipment_id": {"type": "string"}}, "required": ["shipment_id"]}}},
    {"type": "function", "function": {
        "name": "get_evidence_results", "description": "AI analysis results of uploaded evidence (invoice, email, voice, photo).",
        "parameters": {"type": "object", "properties": {"incident_id": {"type": "string"}}, "required": ["incident_id"]}}},
    {"type": "function", "function": {
        "name": "search_sops", "description": "Search company SOPs. Returns the most relevant SOP sections.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]


def _run_tool(db: Session, name: str, args: dict) -> dict:
    if name == "get_incident_details":
        return tool_get_incident_details(db, args["incident_id"])
    if name == "get_temperature_readings":
        return tool_get_temperature_readings(db, args["shipment_id"])
    if name == "get_evidence_results":
        return tool_get_evidence_results(db, args["incident_id"])
    if name == "search_sops":
        return tool_search_sops(args["query"])
    return {"error": f"unknown tool {name}"}


# ---------------------------------------------------------------- mock agent
def _mock_investigate(db: Session, incident_id: str) -> dict:
    details = tool_get_incident_details(db, incident_id)
    shipment = details["shipment"]
    readings = tool_get_temperature_readings(db, shipment["id"])
    evidence = tool_get_evidence_results(db, incident_id)["evidence"]

    minutes = readings.get("minutes_out_of_range") or 0
    lo, hi = shipment["allowed_range_c"]
    max_t = details["max_temp_c"]
    temp_issue = max_t is not None
    description = (details.get("description") or "").lower()
    ev = {e["kind"]: e["result"] for e in evidence}

    email = ev.get("email", {})
    voice = ev.get("voice", {})
    photo = ev.get("photo", {})
    invoice = ev.get("invoice", {}).get("fields", {})
    signals_text = " ".join([description, " ".join(email.get("key_phrases", [])), voice.get("transcript", ""),
                             photo.get("description", "")]).lower()
    damage = (details["type"] == "Package damage" or bool(photo.get("damage_detected"))
              or any(w in signals_text for w in ("dent", "damag", "crush", "torn")))

    sop_hits = []
    if temp_issue or details["type"] == "Temperature excursion":
        sop_hits += tool_search_sops("temperature excursion above range quarantine notify QA")["results"]
    if damage:
        sop_hits += tool_search_sops("damaged package inspection photo segregate")["results"][:2]
    if not sop_hits:
        sop_hits = tool_search_sops(details["type"] + " " + description)["results"]

    if (temp_issue and (minutes >= settings.excursion_high_minutes or max_t - hi >= 2 or lo - max_t >= 2)) or (
            damage and temp_issue):
        severity, why = "High", f"temperature was outside {lo:g}-{hi:g} C for about {minutes} min" + (
            " and package damage was reported" if damage else "")
    elif damage:
        severity, why = "Medium", "package damage reported; product integrity must be checked by QA"
    elif temp_issue and minutes >= 10:
        severity, why = "Medium", f"short excursion of about {minutes} min"
    else:
        severity, why = "Low", "no temperature excursion or damage confirmed from the evidence"

    causes = []
    if "customs" in signals_text:
        causes.append("the vehicle was held at customs")
    if any(w in signals_text for w in ("power", "battery")):
        causes.append("the reefer unit lost mains power and ran on battery")
    root_cause = ("Likely " + " and ".join(causes) + ".") if causes else \
        "Not confirmed from the evidence yet; carrier statement required."

    steps = []
    for hit in sop_hits:
        for line in hit["text"].splitlines():
            line = line.strip()
            if re.match(r"^(\d+\.|-)\s+", line):
                steps.append(re.sub(r"^(\d+\.|-)\s+", "", line))
    steps = list(dict.fromkeys(steps))[:6]

    refs = list(dict.fromkeys(f"{h['document']} - {h['section']}" for h in sop_hits))
    evidence_lines = []
    if invoice:
        evidence_lines.append(f"- Invoice: carrier {invoice.get('carrier')}, range {invoice.get('temperature_range')}, "
                              f"cost {invoice.get('total_cost') or 'n/a'}")
    if email:
        evidence_lines.append(f"- Carrier email: sentiment {email.get('sentiment')}; key points: "
                              f"{', '.join(email.get('key_phrases', [])) or 'none'}")
    if voice.get("transcript"):
        evidence_lines.append(f"- Driver voice note: \"{voice['transcript'][:240]}\"")
    if photo.get("description"):
        evidence_lines.append(f"- Package photo: {photo['description']}")

    route = f"{shipment['id']} ({shipment['product']}, {shipment['origin']} to {shipment['destination']})"
    if temp_issue:
        summary = (f"Shipment {route} breached its {lo:g}-{hi:g} C range. Highest reading {max_t:g} C; "
                   f"about {minutes} minutes out of range.")
        first_line = (f"- First out-of-range reading at {details['first_breach_at'][:16].replace('T', ' ')} UTC, "
                      f"last at {details['last_breach_at'][:16].replace('T', ' ')} UTC.")
    else:
        summary = f"{details['type']} reported for shipment {route}."
        first_line = f"- Reported by {details.get('reported_by') or 'operations'}: {details.get('description') or '-'}"

    md = f"""## Summary
{summary}

## What happened
{first_line}
{chr(10).join(evidence_lines) if evidence_lines else '- No evidence uploaded yet.'}

## Likely root cause
{root_cause}

## Severity
Severity: {severity} - {why}.

## Next steps (per SOP)
{chr(10).join(f'{i + 1}. {s}' for i, s in enumerate(steps)) or '1. Follow the temperature excursion SOP.'}

## SOP references
{chr(10).join(f'- {r}' for r in refs) or '- None found'}

_Draft - requires QA approval before it is final._"""
    return {"content_md": md, "severity": severity, "sop_refs": refs, "generated_by": "mock agent",
            "tool_calls": ["get_incident_details", "get_temperature_readings", "get_evidence_results", "search_sops"]}


# ---------------------------------------------------------------- azure agent
def _azure_investigate(db: Session, incident_id: str) -> dict:
    from .azure_clients import openai_client

    client = openai_client()
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Investigate incident {incident_id} and write the report."}]
    calls, refs = [], []
    for _ in range(8):
        resp = client.chat.completions.create(model=settings.chat_deployment, messages=messages, tools=TOOLS,
                                              max_completion_tokens=6000)
        msg = resp.choices[0].message
        if not msg.tool_calls:
            md = msg.content or ""
            sev = re.search(r"Severity:\s*(Low|Medium|High)", md, re.I)
            return {"content_md": md, "severity": sev.group(1).title() if sev else "Medium",
                    "sop_refs": list(dict.fromkeys(refs)), "generated_by": f"azure ({settings.chat_deployment})",
                    "tool_calls": calls}
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [{"id": tc.id, "type": "function",
                                         "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"}}
                                        for tc in msg.tool_calls]})
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            result = _run_tool(db, tc.function.name, args)
            calls.append(tc.function.name)
            if tc.function.name == "search_sops":
                refs += [f"{r['document']} - {r['section']}" for r in result.get("results", [])]
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result, default=str)})
    raise RuntimeError("Agent did not finish within the tool-call limit")


def investigate(db: Session, incident_id: str) -> dict:
    if settings.llm_mode == "azure":
        return _azure_investigate(db, incident_id)
    return _mock_investigate(db, incident_id)
