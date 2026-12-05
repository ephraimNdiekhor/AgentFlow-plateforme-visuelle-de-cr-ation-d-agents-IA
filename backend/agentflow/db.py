"""Persistance des workflows, des exécutions et du journal des appels d'outils (SQLAlchemy + SQLite)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class WorkflowRow(Base):
    __tablename__ = "workflows"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    definition: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant, onupdate=_maintenant)


class RunRow(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflows.id"))
    thread_id: Mapped[str] = mapped_column(String)
    definition: Mapped[dict] = mapped_column(JSON)  # instantané du workflow au lancement
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, default="running")
    output: Mapped[str | None] = mapped_column(Text, nullable=True)
    pending: Mapped[list | None] = mapped_column(JSON, nullable=True)
    events: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant, onupdate=_maintenant)


class ToolCallLog(Base):
    """Journal exigé par le sujet : workflow, exécution, fonction, arguments, durée, résultat."""

    __tablename__ = "tool_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(String)
    run_id: Mapped[str] = mapped_column(String)
    fonction: Mapped[str] = mapped_column(String)
    arguments: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    duree_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    resultat: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)


def creer_session_factory(url: str):
    args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=args)
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)
