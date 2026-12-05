# Shared OpenRouter configuration and request handling.
import os
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

API_KEY = os.getenv("API_KEY")
OPENROUTER_MODEL = os.getenv(
    "OPENROUTER_MODEL", "baidu/ernie-5.5-flash-preview:free"
).strip()
OPENROUTER_FALLBACK_MODEL = os.getenv("OPENROUTER_FALLBACK_MODEL", "").strip()
OPENROUTER_MAX_TOKENS = int(os.getenv("OPENROUTER_MAX_TOKENS", "8192"))
OPENROUTER_TIMEOUT = int(os.getenv("OPENROUTER_TIMEOUT", "180"))
if OPENROUTER_MAX_TOKENS <= 0 or OPENROUTER_TIMEOUT <= 0:
    raise ValueError("OpenRouter token limit and timeout must be positive")

def call_openrouter(prompt):
    if not API_KEY:
        raise RuntimeError("OpenRouter API key is missing")

    models = [OPENROUTER_MODEL]
    if OPENROUTER_FALLBACK_MODEL and OPENROUTER_FALLBACK_MODEL not in models:
        models.append(OPENROUTER_FALLBACK_MODEL)

    errors = []
    for model in models:
        if not model.endswith(":free"):
            errors.append(f"{model}: Non-free model rejected")
            continue
        try:
            print(f"Requesting OpenRouter model: {model}")
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {API_KEY}",
                         "Content-Type": "application/json"},
                json={"model": model,
                      "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": OPENROUTER_MAX_TOKENS},
                timeout=(15, OPENROUTER_TIMEOUT)
            )
            if response.status_code != 200:
                errors.append(f"{model}: HTTP {response.status_code}")
                if response.status_code in (401, 402, 403):
                    break
                continue
            choice = response.json()["choices"][0]
            content = choice["message"].get("content")
            if choice.get("finish_reason") != "stop":
                errors.append(f"{model}: Incomplete response ({choice.get('finish_reason')})")
                continue
            if not isinstance(content, str) or not content.strip():
                errors.append(f"{model}: Empty or invalid response")
                continue
            print(f"OpenRouter generation successful: {model}")
            return content.strip()
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            errors.append(f"{model}: {type(error).__name__}")
    raise RuntimeError("OpenRouter generation failed: " + "; ".join(errors))
