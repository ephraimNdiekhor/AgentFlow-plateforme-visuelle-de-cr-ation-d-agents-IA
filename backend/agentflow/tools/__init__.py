"""Outils de l'agent AgentFlow : Tool01 (Excel) et Tool02 (fichiers)."""

from agentflow.tools.excel_tool import fabrique_excel
from agentflow.tools.fs_tool import fabrique_fs

FABRIQUES = {"excel_tool": fabrique_excel, "fs_tool": fabrique_fs}

__all__ = ["FABRIQUES", "fabrique_excel", "fabrique_fs"]
