"""API FastAPI d'AgentFlow.

Partie 1 (exigé) : POST /workflows, POST /workflows/{id}/runs.
Déjà présents pour préparer la Partie 2 : GET/PUT /workflows/{id}, POST /workflows/{id}/validate,
POST /runs/{run_id}/decision, GET /runs/{run_id}, GET /runs/{run_id}/events (rejeu SSE),
GET /workflows/{id}/runs.

HYPOTHÈSE (Partie 1) : une exécution est synchrone ; POST .../runs rend la main quand l'agent
a fini ou se met en pause avant une écriture (status "interrupted"). Le flux SSE en direct
viendra en Partie 2 ; pour l'instant /events rejoue les événements enregistrés.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from langgraph.checkpoint.sqlite import SqliteSaver
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from . import settings
from .compiler import WorkflowInvalide, compiler
from .db import RunRow, ToolCallLog, WorkflowRow, creer_session_factory
from .runner import ResultatExecution, executer
from .schema import Workflow
from .validation import valider_workflow


class RunRequest(BaseModel):
    message: str
    # Avec memory=true sur l'Agent, réutiliser le même conversation_id garde l'historique.
    conversation_id: str | None = None


class Decision(BaseModel):
    approve: bool
    comment: str | None = None


class RunOut(BaseModel):
    run_id: str
    workflow_id: str
    status: str
    output: str | None = None
    pending: list[dict] | None = None
    events: list[dict] = []


def create_app(db_url: str | None = None, checkpoint_path: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.sessions = creer_session_factory(db_url or settings.db_url())
        conn = sqlite3.connect(checkpoint_path or settings.checkpoint_path(), check_same_thread=False)
        app.state.checkpointer = SqliteSaver(conn)
        app.state.checkpointer.setup()
        yield
        conn.close()

    app = FastAPI(title="AgentFlow API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    def db(request: Request):
        with request.app.state.sessions() as s:
            yield s

    def _parse(definition: dict) -> Workflow:
        try:
            return Workflow.model_validate(definition)
        except ValidationError as e:
            raise HTTPException(422, detail=json.loads(e.json(include_url=False)))

    def _wf_row(s, wf_id: str) -> WorkflowRow:
        row = s.get(WorkflowRow, wf_id)
        if row is None:
            raise HTTPException(404, f"Workflow inconnu : {wf_id}")
        return row

    def _run_out(run: RunRow) -> RunOut:
        return RunOut(run_id=run.id, workflow_id=run.workflow_id, status=run.status,
                      output=run.output, pending=run.pending, events=run.events or [])

    def _journal(sessions, workflow_id: str, run_id: str):
        def ecrire(entree: dict[str, Any]) -> None:
            with sessions() as s:
                s.add(ToolCallLog(
                    workflow_id=workflow_id, run_id=run_id,
                    fonction=str(entree.get("fonction") or entree.get("name") or "?"),
                    arguments=entree.get("arguments") or entree.get("args"),
                    duree_ms=entree.get("duree_ms") or entree.get("duration_ms"),
                    resultat=str(entree.get("resultat") or entree.get("result") or "")[:4000],
                ))
                s.commit()
        return ecrire

    def _executer(request: Request, s, run: RunRow, **kw) -> RunOut:
        wf = Workflow.model_validate(run.definition)
        try:
            agent = compiler(wf, request.app.state.checkpointer,
                             journal=_journal(request.app.state.sessions, run.workflow_id, run.id))
        except WorkflowInvalide as e:
            raise HTTPException(422, detail=[i.model_dump() for i in e.issues])
        res: ResultatExecution = executer(agent, run.thread_id, **kw)
        run.status, run.output, run.pending = res.status, res.output, res.pending
        run.events = list(run.events or []) + res.events
        s.commit()
        return _run_out(run)

    # ---------- Workflows ----------

    @app.post("/workflows", status_code=201)
    def creer_workflow(definition: dict, s=Depends(db)) -> dict:
        wf = _parse(definition)
        wf.id = wf.id or f"wf-{uuid.uuid4().hex[:8]}"
        if s.get(WorkflowRow, wf.id):
            raise HTTPException(409, f"Le workflow {wf.id} existe déjà (utiliser PUT).")
        data = wf.model_dump(mode="json")
        s.add(WorkflowRow(id=wf.id, name=wf.name, definition=data))
        s.commit()
        return data

    @app.get("/workflows/{wf_id}")
    def charger_workflow(wf_id: str, s=Depends(db)) -> dict:
        return _wf_row(s, wf_id).definition

    @app.put("/workflows/{wf_id}")
    def enregistrer_workflow(wf_id: str, definition: dict, s=Depends(db)) -> dict:
        row = _wf_row(s, wf_id)
        wf = _parse({**definition, "id": wf_id})
        row.name, row.definition = wf.name, wf.model_dump(mode="json")
        s.commit()
        return row.definition

    @app.post("/workflows/{wf_id}/validate")
    def valider(wf_id: str, s=Depends(db)) -> dict:
        issues = valider_workflow(Workflow.model_validate(_wf_row(s, wf_id).definition))
        return {"valid": not any(i.severity == "error" for i in issues),
                "issues": [i.model_dump() for i in issues]}

    # ---------- Exécutions ----------

    @app.post("/workflows/{wf_id}/runs", response_model=RunOut)
    def lancer(wf_id: str, body: RunRequest, request: Request, s=Depends(db)) -> RunOut:
        row = _wf_row(s, wf_id)
        wf = Workflow.model_validate(row.definition)
        run_id = f"run-{uuid.uuid4().hex[:12]}"
        agents = wf.noeuds("agent")
        memoire = bool(agents and agents[0].data.memory)
        thread_id = f"{wf_id}:{body.conversation_id}" if (memoire and body.conversation_id) else run_id
        run = RunRow(id=run_id, workflow_id=wf_id, thread_id=thread_id, definition=row.definition,
                     message=body.message, status="running", events=[])
        s.add(run)
        s.commit()
        return _executer(request, s, run, message=body.message)

    @app.post("/runs/{run_id}/decision", response_model=RunOut)
    def decider(run_id: str, body: Decision, request: Request, s=Depends(db)) -> RunOut:
        run = s.get(RunRow, run_id)
        if run is None:
            raise HTTPException(404, f"Exécution inconnue : {run_id}")
        if run.status != "interrupted":
            raise HTTPException(409, f"Aucune action en attente (statut : {run.status}).")
        run.events = list(run.events or []) + [{"type": "decision", **body.model_dump()}]
        return _executer(request, s, run, decision=body.model_dump())

    @app.get("/runs/{run_id}", response_model=RunOut)
    def lire_run(run_id: str, s=Depends(db)) -> RunOut:
        run = s.get(RunRow, run_id)
        if run is None:
            raise HTTPException(404, f"Exécution inconnue : {run_id}")
        return _run_out(run)

    @app.get("/runs/{run_id}/events")
    def evenements(run_id: str, s=Depends(db)):
        run = s.get(RunRow, run_id)
        if run is None:
            raise HTTPException(404, f"Exécution inconnue : {run_id}")
        events = list(run.events or [])

        def flux():
            for ev in events:
                yield f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"

        return StreamingResponse(flux(), media_type="text/event-stream")

    @app.get("/runs/{run_id}/tool-calls")
    def journal(run_id: str, s=Depends(db)) -> list[dict]:
        rows = s.scalars(select(ToolCallLog).where(ToolCallLog.run_id == run_id).order_by(ToolCallLog.id))
        return [{"fonction": r.fonction, "arguments": r.arguments, "duree_ms": r.duree_ms,
                 "resultat": r.resultat, "created_at": r.created_at.isoformat()} for r in rows]

    @app.get("/workflows/{wf_id}/runs")
    def historique(wf_id: str, s=Depends(db)) -> list[dict]:
        _wf_row(s, wf_id)
        rows = s.scalars(select(RunRow).where(RunRow.workflow_id == wf_id).order_by(RunRow.created_at.desc()))
        return [{"run_id": r.id, "status": r.status, "message": r.message, "output": r.output,
                 "created_at": r.created_at.isoformat()} for r in rows]

    return app


app = create_app()
