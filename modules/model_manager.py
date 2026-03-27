import os
import json
import yaml
import requests
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

try:
    from openai import APIConnectionError, APITimeoutError, RateLimitError
except ImportError:  # pragma: no cover
    APIConnectionError = Exception
    APITimeoutError = Exception
    RateLimitError = Exception


ROOT = Path(__file__).parent.parent
# assignment9/.env then repo asi5/.env (common place for API keys)
load_dotenv(ROOT / ".env")
load_dotenv(ROOT.parent / ".env")
load_dotenv()
MODELS_JSON = ROOT / "config" / "models.json"
PROFILE_YAML = ROOT / "config" / "profiles.yaml"

# OpenAI-compatible providers only (no Gemini SDK; order used for fallback)
_DEFAULT_FALLBACK_ORDER = ("openrouter", "cerebras", "longcat")


def _should_failover(exc: Exception) -> bool:
    """Retry with another provider on credit/billing/rate-limit/transient errors."""
    status = getattr(exc, "status_code", None)
    if status is not None:
        return status in (401, 402, 403, 429, 500, 502, 503, 529)
    if isinstance(exc, (APIConnectionError, APITimeoutError)):
        return True
    if isinstance(exc, RateLimitError):
        return True
    err = str(exc).lower()
    return any(
        x in err
        for x in (
            "402",
            "429",
            "insufficient credits",
            "rate limit",
            "billing",
            "payment",
            "credit",
            "quota",
            "overloaded",
        )
    )


class ModelManager:
    def __init__(self):
        self.config = json.loads(MODELS_JSON.read_text())
        self.profile = yaml.safe_load(PROFILE_YAML.read_text())

        self.text_model_key = self.profile["llm"]["text_generation"]
        self.model_info = self.config["models"][self.text_model_key]
        self.model_type = self.model_info["type"]
        self._last_provider_used: str | None = None

    def _fallback_chain(self) -> list[str]:
        raw = (os.getenv("LLM_FALLBACK_ORDER") or "").strip()
        if raw:
            order = [p.strip() for p in raw.split(",") if p.strip()]
        else:
            order = list(_DEFAULT_FALLBACK_ORDER)
        primary = self.text_model_key
        seen: set[str] = set()
        chain: list[str] = []
        for key in [primary] + order:
            if key in seen:
                continue
            if key not in self.config["models"]:
                continue
            if self.config["models"][key].get("type") != "openai_compatible":
                continue
            seen.add(key)
            chain.append(key)
        return chain

    def _call_openai_compatible(self, model_key: str, prompt: str) -> str:
        info = self.config["models"][model_key]
        api_key = (os.getenv(info["api_key_env"]) or "").strip().strip('"').strip("'")
        if not api_key:
            raise RuntimeError(f"MISSING_KEY:{info['api_key_env']}")

        client_kw: dict[str, Any] = {
            "api_key": api_key,
            "base_url": info["base_url"].rstrip("/"),
        }
        headers = {k: v for k, v in (info.get("headers") or {}).items() if v}
        if headers:
            client_kw["default_headers"] = headers

        client = OpenAI(**client_kw)
        response = client.chat.completions.create(
            model=info["model"],
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=1200,
        )
        return (response.choices[0].message.content or "").strip()

    async def generate_text(self, prompt: str) -> str:
        if self.model_type == "openai_compatible":
            return self._openai_compatible_generate(prompt)

        elif self.model_type == "ollama":
            return self._ollama_generate(prompt)

        raise NotImplementedError(f"Unsupported model type: {self.model_type}")

    def _openai_compatible_generate(self, prompt: str) -> str:
        chain = self._fallback_chain()
        if not chain:
            raise RuntimeError(
                "No openai_compatible providers configured for fallback. "
                "Check config/models.json and llm.text_generation in profiles.yaml."
            )

        last_error: Exception | None = None
        tried: list[str] = []

        for model_key in chain:
            info = self.config["models"][model_key]
            env_name = info["api_key_env"]
            if not (os.getenv(env_name) or "").strip():
                print(f"[llm] skip {model_key}: {env_name} not set")
                continue

            try:
                text = self._call_openai_compatible(model_key, prompt)
                if model_key != self.text_model_key and tried:
                    print(f"[llm] failover OK: using {model_key} (after: {', '.join(tried)})")
                self._last_provider_used = model_key
                return text
            except Exception as e:
                if isinstance(e, RuntimeError) and str(e).startswith("MISSING_KEY:"):
                    continue
                last_error = e
                tried.append(f"{model_key}: {e!s}")
                if not _should_failover(e):
                    raise
                print(f"[llm] {model_key} failed: {e!s} — trying next provider...")

        msg = (
            "All LLM providers failed or had no API key. "
            "Set OPENROUTER_API_KEY, CEREBRAS_API_KEY, and/or LONGCAT_API_KEY in "
            ".env (or add credits). "
            f"Tried chain: {chain}. Details: {tried or last_error}"
        )
        raise RuntimeError(msg) from last_error

    def _ollama_generate(self, prompt: str) -> str:
        response = requests.post(
            self.model_info["url"]["generate"],
            json={"model": self.model_info["model"], "prompt": prompt, "stream": False}
        )
        response.raise_for_status()
        return response.json()["response"].strip()
