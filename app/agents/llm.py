from langchain_groq import ChatGroq

from app.core.config import settings


def get_primary_llm(temperature: float = 0.1) -> ChatGroq:
    """Low temperature — we want consistent field extraction, not creative writing."""
    return ChatGroq(
        model_name=settings.GROQ_MODEL,
        groq_api_key=settings.GROQ_API_KEY,
        temperature=temperature,
    )


def get_fallback_llm(temperature: float = 0.1) -> ChatGroq:
    return ChatGroq(
        model_name=settings.GROQ_FALLBACK_MODEL,
        groq_api_key=settings.GROQ_API_KEY,
        temperature=temperature,
    )