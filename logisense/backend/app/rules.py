"""Temperature rule engine - deliberately NOT AI.

Every reading is stored. If it is outside the shipment's allowed range, an
incident is created (or the open incident for that shipment is updated).
"""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Incident, Reading, Shipment

CLOSED_STATUSES = ("Approved", "Rejected")


def next_incident_id(db: Session) -> str:
    count = db.scalar(select(func.count()).select_from(Incident)) or 0
    return f"INC-{count + 1:04d}"


def process_reading(db: Session, shipment: Shipment, temperature: float, recorded_at: datetime) -> Incident | None:
    db.add(Reading(shipment_id=shipment.id, temperature=temperature, recorded_at=recorded_at))

    in_range = shipment.temp_min <= temperature <= shipment.temp_max
    if in_range:
        db.commit()
        return None

    incident = db.scalar(
        select(Incident)
        .where(Incident.shipment_id == shipment.id, Incident.type == "Temperature excursion",
               Incident.status.not_in(CLOSED_STATUSES))
        .order_by(Incident.created_at.desc())
    )
    if incident is None:
        incident = Incident(
            id=next_incident_id(db),
            shipment_id=shipment.id,
            type="Temperature excursion",
            source="Rule engine",
            status="Open",
            max_temp=temperature,
            first_breach_at=recorded_at,
            last_breach_at=recorded_at,
        )
        db.add(incident)
        shipment.status = "Incident open"
    else:
        incident.first_breach_at = min(filter(None, [incident.first_breach_at, recorded_at]))
        incident.last_breach_at = max(filter(None, [incident.last_breach_at, recorded_at]))
        # track the worst reading (furthest from the allowed range)
        def gap(t: float) -> float:
            return max(shipment.temp_min - t, t - shipment.temp_max, 0)
        if incident.max_temp is None or gap(temperature) > gap(incident.max_temp):
            incident.max_temp = temperature

    db.commit()
    return incident


def minutes_out_of_range(readings: list[Reading], temp_min: float, temp_max: float) -> int:
    """Approximate time spent outside the range, using the gaps between readings."""
    ordered = sorted(readings, key=lambda r: r.recorded_at)
    total = 0.0
    for prev, cur in zip(ordered, ordered[1:]):
        if not (temp_min <= prev.temperature <= temp_max):
            total += (cur.recorded_at - prev.recorded_at).total_seconds() / 60
    return int(round(total))
