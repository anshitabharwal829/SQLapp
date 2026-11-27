# OLLAMA setup

import requests
from langchain_community.llms import Ollama

import config


def list_models():
    res = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=5)
    res.raise_for_status()
    return [m["name"] for m in res.json()["models"]]


def default_model(installed):
    """The configured model if installed, otherwise the best available fallback."""
    if config.OLLAMA_MODEL in installed:
        return config.OLLAMA_MODEL
    for prefix in ("qwen2.5", "qwen", "llama", "mistral"):
        for name in installed:
            if name.startswith(prefix):
                return name
    return installed[0] if installed else None


def get_llm(model=None):
    installed = list_models()
    model = model or default_model(installed)
    if model not in installed:
        raise ValueError(f"Model '{model}' is not installed in Ollama.")
    return Ollama(
        model=model,
        base_url=config.OLLAMA_URL,
        temperature=0,
        num_predict=400,
        timeout=config.LLM_TIMEOUT,
    ), model
