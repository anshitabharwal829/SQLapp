# OLLAMA setup

from langchain_community.llms import Ollama

def get_llm():
    return Ollama(
        model = "qwen2.5:7b",
        base_url = "http://localhost:11434",
        temperature = 0
    )