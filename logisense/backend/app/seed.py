"""Sample (synthetic) shipments, inserted once on first start."""
from sqlalchemy.orm import Session

from .config import settings
from .models import Shipment

SHIPMENTS = [
    ("SHP-1042", "Oncology vials (synthetic)", "Frankfurt", "Milan", "EuroCold Logistics"),
    ("SHP-1043", "Vaccine cartons (synthetic)", "Basel", "Lyon", "AlpFreight"),
    ("SHP-1044", "Insulin pens (synthetic)", "Mumbai", "Dubai", "SkyChill Air"),
    ("SHP-1045", "Biologics kit (synthetic)", "Dublin", "Madrid", "EuroCold Logistics"),
]


def seed(db: Session) -> None:
    if db.query(Shipment).count():
        return
    for sid, product, origin, dest, carrier in SHIPMENTS:
        db.add(Shipment(id=sid, product=product, origin=origin, destination=dest, carrier=carrier,
                        temp_min=settings.temp_min, temp_max=settings.temp_max))
    db.commit()
