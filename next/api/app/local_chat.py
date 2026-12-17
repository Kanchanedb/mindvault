"""Local-only structured suggestions for categories and actions."""

import json

import requests

from .config import OLLAMA_CHAT_MODEL
from .vision import VisionUnavailable, local_endpoint


def structured_chat(payload, instructions, schema):
    model = OLLAMA_CHAT_MODEL
    if "cloud" in model.casefold():
        raise VisionUnavailable("Choose a local chat model.")
    endpoint = local_endpoint()
    with requests.Session() as client:
        client.trust_env = False
        info = client.post(endpoint + "/api/show", json={"model": model}, timeout=4, allow_redirects=False)
        if info.status_code != 200:
            raise VisionUnavailable("Local chat is unavailable.")
        settings = info.json()
        if not isinstance(settings, dict) or settings.get("remote_host") or settings.get("remote_model"):
            raise VisionUnavailable("A local model is required.")
        response = client.post(endpoint + "/api/chat", json={
            "model": model, "stream": False, "format": schema.model_json_schema(),
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            "options": {"temperature": 0.15, "num_predict": 320},
        }, timeout=(4, 40), allow_redirects=False)
        if response.status_code != 200:
            raise VisionUnavailable("Local chat is unavailable.")
        return schema.model_validate_json(response.json()["message"]["content"])
