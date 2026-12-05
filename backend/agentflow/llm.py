"""Création du modèle de langage décrit par le bloc Agent, et modèle simulé pour les tests."""
from __future__ import annotations

from typing import Any, Callable, Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from .schema import AgentData

# Modèles simulés enregistrés par nom (provider "fake"), utilisés par les tests sans réseau.
FAKE_MODELS: dict[str, Callable[[], BaseChatModel]] = {}


def deviner_fournisseur(model: str) -> str:
    m = model.lower()
    if m.startswith("gemini"):
        return "google"
    if m.startswith(("llama", "mixtral", "gemma", "qwen", "openai/", "meta-llama/", "moonshotai/")):
        # HYPOTHÈSE : ces familles passent par GroqCloud ; pour Ollama, préciser provider="ollama".
        return "groq"
    return "ollama"


def creer_modele(data: AgentData) -> BaseChatModel:
    fournisseur = data.provider or deviner_fournisseur(data.model)
    if fournisseur == "fake":
        if data.model not in FAKE_MODELS:
            raise ValueError(f"Modèle simulé inconnu : {data.model}")
        return FAKE_MODELS[data.model]()
    if fournisseur == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI  # clé : GOOGLE_API_KEY

        return ChatGoogleGenerativeAI(model=data.model, temperature=data.temperature)
    if fournisseur == "groq":
        from langchain_groq import ChatGroq  # clé : GROQ_API_KEY

        return ChatGroq(model=data.model, temperature=data.temperature)
    if fournisseur == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(model=data.model, temperature=data.temperature)
    raise ValueError(f"Fournisseur inconnu : {fournisseur}")


class ScriptedChatModel(BaseChatModel):
    """Modèle simulé : rejoue une liste de réponses, sans réseau.

    La réponse choisie dépend du nombre d'AIMessage déjà présents dans l'historique,
    pas d'un compteur interne : le script reste juste après une interruption et une
    reprise, même si le graphe est recompilé entre-temps.
    Chaque étape est un AIMessage ou une fonction(messages) -> AIMessage.
    """

    steps: list[Any]

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedChatModel":
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        rang = sum(isinstance(m, AIMessage) for m in messages)
        if rang >= len(self.steps):
            msg = AIMessage(content="(script terminé)")
        else:
            step = self.steps[rang]
            msg = step(messages) if callable(step) else step
            msg = msg.model_copy()
        return ChatResult(generations=[ChatGeneration(message=msg)])
