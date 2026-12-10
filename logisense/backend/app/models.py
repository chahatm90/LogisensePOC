"""Database tables."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer
from sqlalchemy import Unicode as String  # NVARCHAR on Azure SQL (keeps °C etc.), VARCHAR on SQLite
from sqlalchemy import UnicodeText as Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Shipment(Base):
    __tablename__ = "shipments"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # e.g. SHP-1042
    product: Mapped[str] = mapped_column(String(120))
    origin: Mapped[str] = mapped_column(String(80))
    destination: Mapped[str] = mapped_column(String(80))
    carrier: Mapped[str] = mapped_column(String(80))
    temp_min: Mapped[float] = mapped_column(Float, default=2)
    temp_max: Mapped[float] = mapped_column(Float, default=8)
    status: Mapped[str] = mapped_column(String(30), default="In transit")


class Reading(Base):
    __tablename__ = "readings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)
    temperature: Mapped[float] = mapped_column(Float)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # e.g. INC-0001
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)
    type: Mapped[str] = mapped_column(String(40), default="Temperature excursion")
    status: Mapped[str] = mapped_column(String(30), default="Open")
    source: Mapped[str] = mapped_column(String(20), default="Rule engine")  # Rule engine | Manual
    reported_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Temperature details (empty for incidents reported manually without readings)
    max_temp: Mapped[float | None] = mapped_column(Float, nullable=True)
    first_breach_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_breach_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    shipment: Mapped[Shipment] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="incident", order_by="Evidence.id")
    reports: Mapped[list["Report"]] = relationship(back_populates="incident", order_by="Report.id")


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # invoice | email | voice | photo
    filename: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(500))
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    incident: Mapped[Incident] = relationship(back_populates="evidence")


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    content_md: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10))
    sop_refs: Mapped[str] = mapped_column(Text, default="")
    generated_by: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="Draft")  # Draft | Approved | Rejected
    reviewer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    incident: Mapped[Incident] = relationship(back_populates="reports")
