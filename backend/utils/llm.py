"""
utils/llm.py – Azure OpenAI client factory
"""
import logging
from langchain_openai import AzureChatOpenAI
from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def get_llm(temperature: float = 0.7, max_tokens: int = 4096) -> AzureChatOpenAI:
    """Return a fresh AzureChatOpenAI instance with the requested settings.
    
    NOTE: We do NOT cache here because callers pass different temperatures
    and token limits — caching the first instance caused all subsequent calls
    to silently use wrong settings.
    """
    if not settings.azure_openai_api_key or not settings.azure_openai_endpoint:
        raise ValueError(
            "Azure OpenAI credentials not configured. "
            "Set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY in .env"
        )
    return AzureChatOpenAI(
        azure_endpoint=settings.azure_openai_endpoint,
        api_key=settings.azure_openai_api_key,
        api_version=settings.azure_openai_api_version,
        azure_deployment=settings.azure_openai_deployment,
        temperature=temperature,
        max_tokens=max_tokens,
    )
