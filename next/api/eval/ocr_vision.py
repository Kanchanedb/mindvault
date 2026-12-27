"""Compare two synthetic recipe images with local Tesseract, Ask and a separate image read."""

import base64
import hashlib
import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import requests

ASSETS = Path(__file__).resolve().parents[3] / "assets"
FILES = ("soup-clear.png", "soup-blurred.png")
QUESTION = "How many minutes should the soup simmer?"
READ = f"{QUESTION} Read only the image. Return the number and unit, or UNCLEAR if unsure."
BASE = "http://127.0.0.1:11434"
CHAT = "llama3.2:3b"


def read_image(client, model, pixels):
    # A fresh request for each PNG. No filename, OCR, reference value or proposed answer.
    response = client.post(BASE + "/api/chat", json={
        "model": model, "stream": False, "think": False,
        "messages": [{"role": "user", "content": READ,
                      "images": [base64.b64encode(pixels).decode("ascii")]}],
        "options": {"temperature": 0, "seed": 42, "num_predict": 80},
    }, timeout=(5, 120), allow_redirects=False)
    response.raise_for_status()
    result = response.json()
    value = result["message"]["content"].strip()
    if not value or not result.get("done") or result.get("done_reason") == "length":
        raise RuntimeError("Incomplete image read")
    return value


def run():
    from app import ask, services, vision

    cases = []
    with requests.Session() as client:
        client.trust_env = False
        version = client.get(BASE + "/api/version", timeout=5, allow_redirects=False).json()["version"]
        tags = client.get(BASE + "/api/tags", timeout=5, allow_redirects=False).json()["models"]
        models = {}
        for model in (CHAT, vision.MODEL):
            tag = next((t for t in tags if t["name"] == model), None)
            if not tag:
                raise SystemExit(f"Install {model} locally first.")
            info = client.post(BASE + "/api/show", json={"model": model}, timeout=5, allow_redirects=False)
            info.raise_for_status()
            if any(m.get("remote_host") or m.get("remote_model") for m in (tag, info.json())):
                raise SystemExit("This example requires local models.")
            models[model] = tag["digest"]
        for name in FILES:
            path = ASSETS / name
            if path.is_symlink() or path.resolve().parent != ASSETS:
                raise SystemExit("Expected a public fixture in assets/.")
            pixels = path.read_bytes()
            text, status = services.extract_text_with_status(path)
            if not text:
                raise RuntimeError(f"{name}: {status}")
            cases.append({"file": name, "sha256": hashlib.sha256(pixels).hexdigest(), "ocr": text,
                          "image_read": read_image(client, vision.MODEL, pixels)})

    # Supply exactly one source. Ask sees only the extracted text and a neutral filename.
    for case in cases:
        source = {"id": "1", "original_name": "recipe.png", "extracted_text": case["ocr"]}
        reply = ask.answer_from_library(QUESTION, [source])
        case["answer"] = reply["answer"]
        case["excerpts"] = [s["excerpt"] for s in reply["sources"]]
    print(json.dumps({
        "tesseract": subprocess.check_output(["tesseract", "--version"], text=True).splitlines()[0],
        "ollama": version, "models": models, "question": QUESTION, "image_prompt": READ,
        "reference": "Simmer the soup for 35 minutes.", "cases": cases,
    }, indent=2))


if __name__ == "__main__":
    with patch.dict(os.environ, OLLAMA_BASE_URL=BASE, OLLAMA_CHAT_MODEL=CHAT, NO_PROXY="*", no_proxy="*"):
        run()
