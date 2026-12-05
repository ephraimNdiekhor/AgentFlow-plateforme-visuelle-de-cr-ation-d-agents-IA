"""Contrat JSON du workflow : un modèle Pydantic par type de bloc.

Le format reprend les nodes/edges de React Flow (toObject()). Les champs propres à
React Flow (width, height, selected, dragging...) sont acceptés et conservés.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Position(BaseModel):
    x: float = 0
    y: float = 0


# ---------- Configuration (data) de chaque bloc ----------

class InputData(BaseModel):
    model_config = ConfigDict(extra="allow")
    welcome_message: str = "Bonjour, que puis-je faire pour vous ?"


class AgentData(BaseModel):
    model_config = ConfigDict(extra="allow", protected_namespaces=())
    # HYPOTHÈSE : "provider" est optionnel ; s'il manque, il est déduit du nom du modèle
    # (gemini-* -> google, llama/mixtral/qwen sur Groq -> groq, sinon ollama).
    provider: Literal["google", "groq", "ollama", "fake"] | None = None
    model: str = ""
    temperature: float = Field(0.0, ge=0, le=2)
    system_prompt: str = ""
    max_iterations: int = Field(10, ge=1, le=100)
    memory: bool = True


class ExcelToolConfig(BaseModel):
    model_config = ConfigDict(extra="allow")
    root: str
    allow_read: bool = True
    allow_write: bool = False
    human_review: bool = True
    max_rows: int = Field(500, ge=1)


class FsToolConfig(BaseModel):
    model_config = ConfigDict(extra="allow")
    root: str
    extensions: list[str] = Field(default_factory=lambda: [".xlsx", ".csv", ".txt"])
    allow_write: bool = False
    allow_delete: bool = False
    human_review: bool = True
    max_read_bytes: int = Field(20 * 1024, ge=1)


class OutputData(BaseModel):
    model_config = ConfigDict(extra="allow")
    format: Literal["text", "markdown"] = "markdown"


# ---------- Blocs ----------

class _BaseNode(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    position: Position = Field(default_factory=Position)


class InputNode(_BaseNode):
    type: Literal["input"]
    data: InputData = Field(default_factory=InputData)


class AgentNode(_BaseNode):
    type: Literal["agent"]
    data: AgentData = Field(default_factory=AgentData)


class ExcelToolNode(_BaseNode):
    type: Literal["excel_tool"]
    data: ExcelToolConfig


class FsToolNode(_BaseNode):
    type: Literal["fs_tool"]
    data: FsToolConfig


class OutputNode(_BaseNode):
    type: Literal["output"]
    data: OutputData = Field(default_factory=OutputData)


Node = Annotated[
    Union[InputNode, AgentNode, ExcelToolNode, FsToolNode, OutputNode],
    Field(discriminator="type"),
]

TOOL_TYPES = {"excel_tool", "fs_tool"}


class Edge(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str | None = None
    source: str
    target: str
    sourceHandle: str | None = None
    targetHandle: str | None = None


class Workflow(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str | None = None
    name: str = "Workflow sans nom"
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ids_coherents(self) -> "Workflow":
        ids = [n.id for n in self.nodes]
        doublons = {i for i in ids if ids.count(i) > 1}
        if doublons:
            raise ValueError(f"Identifiants de blocs en double : {sorted(doublons)}")
        connus = set(ids)
        for e in self.edges:
            for bout in (e.source, e.target):
                if bout not in connus:
                    raise ValueError(f"Lien vers un bloc inconnu : {bout}")
        return self

    # Aides utilisées par le compilateur (noms du sujet)
    def noeud(self, node_id: str):
        return next(n for n in self.nodes if n.id == node_id)

    def noeuds(self, type_: str) -> list:
        return [n for n in self.nodes if n.type == type_]

    def noeud_unique(self, type_: str):
        trouves = self.noeuds(type_)
        if len(trouves) != 1:
            raise ValueError(f"Il faut exactement un bloc {type_} (trouvé : {len(trouves)})")
        return trouves[0]

    def relies_a(self, target_id: str, poignee: str | None = None) -> list:
        """Blocs dont un lien arrive sur target_id (sur la poignée donnée si précisée)."""
        return [
            self.noeud(e.source)
            for e in self.edges
            if e.target == target_id and (poignee is None or e.targetHandle == poignee)
        ]


class ValidationIssue(BaseModel):
    node_id: str | None = None
    message: str
    severity: Literal["error", "warning"] = "error"
