"""LogiSense backend - FastAPI.

Run locally:  uvicorn app.main:app --reload --port 8000
API docs:     http://localhost:8000/docs
"""
import json
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import agent, evidence, rules
from .config import settings
from .db import get_db, init_db, SessionLocal
from .models import Evidence, Incident, Reading, Report, Shipment, utcnow
from .seed import seed
from .storage import storage


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed(db)
    yield


app = FastAPI(title="LogiSense API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

MAX_UPLOAD_BYTES = 15 * 1024 * 1024


# ---------------------------------------------------------------- schemas
class ReadingIn(BaseModel):
    shipment_id: str
    temperature: float
    recorded_at: datetime | None = None


INCIDENT_TYPES = ["Temperature excursion", "Package damage", "Shipment delay", "Other"]


class ShipmentIn(BaseModel):
    id: str
    product: str
    origin: str
    destination: str
    carrier: str
    temp_min: float = 2
    temp_max: float = 8


class IncidentIn(BaseModel):
    shipment_id: str
    type: str
    description: str
    reported_by: str


class ReviewIn(BaseModel):
    decision: str  # approve | reject
    reviewer: str
    comment: str | None = None


# ---------------------------------------------------------------- serializers
def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") + "Z" if dt else None


def shipment_out(s: Shipment, db: Session) -> dict:
    last = db.scalar(select(Reading).where(Reading.shipment_id == s.id).order_by(Reading.recorded_at.desc()))
    return {"id": s.id, "product": s.product, "origin": s.origin, "destination": s.destination, "carrier": s.carrier,
            "temp_min": s.temp_min, "temp_max": s.temp_max, "status": s.status,
            "last_temp": last.temperature if last else None, "last_reading_at": _iso(last.recorded_at) if last else None}


def report_out(r: Report) -> dict:
    return {"id": r.id, "incident_id": r.incident_id, "content_md": r.content_md, "severity": r.severity,
            "sop_refs": [x for x in r.sop_refs.split("\n") if x], "generated_by": r.generated_by, "status": r.status,
            "reviewer": r.reviewer, "review_comment": r.review_comment, "created_at": _iso(r.created_at),
            "reviewed_at": _iso(r.reviewed_at)}


def incident_out(i: Incident, full: bool = False) -> dict:
    data = {"id": i.id, "shipment_id": i.shipment_id, "type": i.type, "status": i.status, "max_temp": i.max_temp,
            "source": i.source, "reported_by": i.reported_by, "description": i.description,
            "first_breach_at": _iso(i.first_breach_at), "last_breach_at": _iso(i.last_breach_at),
            "created_at": _iso(i.created_at), "evidence_count": len(i.evidence)}
    if full:
        data["evidence"] = [{"id": e.id, "kind": e.kind, "filename": e.filename, "created_at": _iso(e.created_at),
                             "result": json.loads(e.result_json or "{}")} for e in i.evidence]
        data["report"] = report_out(i.reports[-1]) if i.reports else None
    return data


# ---------------------------------------------------------------- routes
@app.get("/api/health")
def health():
    return {"status": "ok", "ai_mode": settings.ai_mode, "llm_mode": settings.llm_mode, "storage_mode": settings.storage_mode}


@app.get("/api/config")
def config():
    return {"ai_mode": settings.ai_mode, "storage_mode": settings.storage_mode,
            "temp_min": settings.temp_min, "temp_max": settings.temp_max, "incident_types": INCIDENT_TYPES}


@app.get("/api/shipments")
def list_shipments(db: Session = Depends(get_db)):
    return [shipment_out(s, db) for s in db.scalars(select(Shipment).order_by(Shipment.id)).all()]


@app.post("/api/shipments", status_code=201)
def create_shipment(body: ShipmentIn, db: Session = Depends(get_db)):
    sid = body.id.strip().upper()
    if not re.fullmatch(r"SHP-\d{3,6}", sid):
        raise HTTPException(400, "Shipment ID must look like SHP-1050")
    if db.get(Shipment, sid):
        raise HTTPException(409, f"Shipment {sid} already exists")
    if body.temp_min >= body.temp_max:
        raise HTTPException(400, "Minimum temperature must be lower than maximum temperature")
    for field in ("product", "origin", "destination", "carrier"):
        if not getattr(body, field).strip():
            raise HTTPException(400, f"{field} is required")
    s = Shipment(id=sid, product=body.product.strip(), origin=body.origin.strip(), destination=body.destination.strip(),
                 carrier=body.carrier.strip(), temp_min=body.temp_min, temp_max=body.temp_max)
    db.add(s)
    db.commit()
    return shipment_out(s, db)


@app.get("/api/shipments/{shipment_id}/readings")
def shipment_readings(shipment_id: str, db: Session = Depends(get_db)):
    rows = db.scalars(select(Reading).where(Reading.shipment_id == shipment_id).order_by(Reading.recorded_at)).all()
    return [{"temperature": r.temperature, "recorded_at": _iso(r.recorded_at)} for r in rows]


@app.post("/api/readings")
def add_reading(body: ReadingIn, db: Session = Depends(get_db)):
    shipment = db.get(Shipment, body.shipment_id)
    if not shipment:
        raise HTTPException(404, "Shipment not found")
    at = body.recorded_at or utcnow()
    if at.tzinfo:
        at = at.astimezone(timezone.utc).replace(tzinfo=None)
    incident = rules.process_reading(db, shipment, body.temperature, at)
    return {"stored": True, "in_range": incident is None, "incident_id": incident.id if incident else None}


@app.get("/api/incidents")
def list_incidents(db: Session = Depends(get_db)):
    return [incident_out(i) for i in db.scalars(select(Incident).order_by(Incident.created_at.desc())).all()]


@app.post("/api/incidents", status_code=201)
def report_incident(body: IncidentIn, db: Session = Depends(get_db)):
    """Manual incident raised by the operations team from the UI."""
    shipment = db.get(Shipment, body.shipment_id)
    if not shipment:
        raise HTTPException(404, "Shipment not found")
    if body.type not in INCIDENT_TYPES:
        raise HTTPException(400, f"type must be one of {INCIDENT_TYPES}")
    if not body.description.strip() or not body.reported_by.strip():
        raise HTTPException(400, "Description and reporter name are required")
    # Temperature details stay empty here; the agent still reads the shipment's readings during investigation.
    inc = Incident(id=rules.next_incident_id(db), shipment_id=shipment.id, type=body.type, source="Manual",
                   reported_by=body.reported_by.strip(), description=body.description.strip(), status="Open")
    db.add(inc)
    shipment.status = "Incident open"
    db.commit()
    return incident_out(inc)


@app.get("/api/incidents/{incident_id}")
def get_incident(incident_id: str, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    data = incident_out(inc, full=True)
    data["shipment"] = shipment_out(inc.shipment, db)
    return data


@app.post("/api/incidents/{incident_id}/evidence")
async def upload_evidence(incident_id: str, kind: str = Form(...), file: UploadFile = File(...),
                          db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if kind not in evidence.KINDS:
        raise HTTPException(400, f"kind must be one of {evidence.KINDS}")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 15 MB)")

    filename = (file.filename or f"{kind}.bin").replace("/", "_").replace("\\", "_")
    path = storage.save(f"{incident_id}/{kind}/{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}", data)
    try:
        result = evidence.analyze(kind, filename, data, inc.shipment)
    except Exception as exc:  # keep the upload, report the AI error
        result = {"engine": settings.ai_mode, "error": str(exc)}

    item = Evidence(incident_id=incident_id, kind=kind, filename=filename, storage_path=path,
                    result_json=json.dumps(result, default=str))
    db.add(item)
    if inc.status == "Open":
        inc.status = "Evidence uploaded"
    db.commit()
    return {"id": item.id, "kind": kind, "filename": filename, "result": result}


@app.post("/api/incidents/{incident_id}/investigate")
def investigate(incident_id: str, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if inc.status in rules.CLOSED_STATUSES:
        raise HTTPException(409, "Incident is already closed")
    inc.status = "Under investigation"
    db.commit()
    try:
        out = agent.investigate(db, incident_id)
    except Exception as exc:
        inc.status = "Evidence uploaded" if inc.evidence else "Open"
        db.commit()
        raise HTTPException(502, f"Investigation failed: {exc}")

    # The backend (not the agent) saves the report - diagram step 8
    report = Report(incident_id=incident_id, content_md=out["content_md"], severity=out["severity"],
                    sop_refs="\n".join(out["sop_refs"]), generated_by=out["generated_by"])
    db.add(report)
    inc.status = "Draft ready"
    db.commit()
    storage.save(f"{incident_id}/reports/report_{report.id}.md", out["content_md"].encode("utf-8"))
    return {**report_out(report), "tool_calls": out.get("tool_calls", [])}


@app.post("/api/reports/{report_id}/review")
def review_report(report_id: int, body: ReviewIn, db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if not report:
        raise HTTPException(404, "Report not found")
    if body.decision not in ("approve", "reject"):
        raise HTTPException(400, "decision must be approve or reject")
    if not body.reviewer.strip():
        raise HTTPException(400, "reviewer is required")
    report.status = "Approved" if body.decision == "approve" else "Rejected"
    report.reviewer = body.reviewer.strip()
    report.review_comment = body.comment
    report.reviewed_at = utcnow()
    inc = report.incident
    inc.status = report.status
    if report.status == "Approved":
        inc.shipment.status = "Incident closed"
    db.commit()
    return report_out(report)
