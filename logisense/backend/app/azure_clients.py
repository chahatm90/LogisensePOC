"""Lazily created Azure clients (only imported when AI_MODE=azure).

All Entra-based: DefaultAzureCredential picks up `az login` on your laptop and
the App Service Managed Identity in the cloud, so no keys live in code.
"""
from functools import lru_cache

from .config import settings

COGNITIVE_SCOPE = "https://cognitiveservices.azure.com/.default"


@lru_cache
def credential():
    from azure.identity import DefaultAzureCredential

    return DefaultAzureCredential()


@lru_cache
def openai_client():
    """OpenAI-compatible client for the Foundry resource (Entra token, no key).

    Uses the /openai/v1/ route, which serves OpenAI models (gpt-5-mini ...) and the other
    models sold directly by Azure (gpt-oss-120b, DeepSeek, Llama ...). `model=` is the DEPLOYMENT name.
    """
    from azure.identity import get_bearer_token_provider
    from openai import OpenAI

    if not settings.azure_openai_endpoint:
        raise RuntimeError("AI_MODE=azure needs AZURE_OPENAI_ENDPOINT in .env")
    return OpenAI(
        base_url=settings.azure_openai_endpoint.rstrip("/") + "/openai/v1/",
        api_key=get_bearer_token_provider(credential(), COGNITIVE_SCOPE),
    )


@lru_cache
def language_client():
    from azure.ai.textanalytics import TextAnalyticsClient

    if not settings.language_endpoint:
        raise RuntimeError("AI_MODE=azure needs LANGUAGE_ENDPOINT in .env")
    return TextAnalyticsClient(endpoint=settings.language_endpoint, credential=credential())
