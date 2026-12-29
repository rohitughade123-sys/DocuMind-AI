from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_effective_config, get_settings
from app.models.db_models import APIUsageLog


class LLMConfigurationError(RuntimeError):
    """Raised when the configured LLM provider is missing an API key or invalid."""


class LLMAPIError(RuntimeError):
    """Raised when the external LLM API returns an error or times out."""


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0


def _estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    m = model.lower()
    if "flash" in m:
        return round((prompt_tokens * 0.075 + completion_tokens * 0.30) / 1_000_000, 6)
    if "pro" in m:
        return round((prompt_tokens * 1.25 + completion_tokens * 5.0) / 1_000_000, 6)
    if "mini" in m:
        return round((prompt_tokens * 0.15 + completion_tokens * 0.60) / 1_000_000, 6)
    return 0.0


def get_llm_status() -> Dict[str, Any]:
    s = get_settings()
    cfg = get_effective_config()
    provider = (cfg["llm_provider"] or "gemini").lower().strip()
    if provider == "gemini":
        has_key = bool(os.environ.get("GEMINI_API_KEY") or s.GEMINI_API_KEY)
        model = cfg["gemini_model"]
        msg = "Gemini API configured." if has_key else "GEMINI_API_KEY is not set. Add it to .env to enable AI generation."
    elif provider == "openai_compatible":
        has_key = bool(os.environ.get("OPENAI_API_KEY") or s.OPENAI_API_KEY)
        model = cfg["openai_model"]
        msg = "OpenAI-compatible API configured." if has_key else "OPENAI_API_KEY is not set. Add it to .env to enable AI generation."
    else:
        has_key = False
        model = "none"
        msg = "LLM provider is set to 'none'. Local search, parsing, and retrieval still work."
    return {
        "provider": provider,
        "model": model,
        "configured": has_key,
        "message": msg,
    }


def _log_usage(
    db: Optional[Session],
    workspace_id: Optional[int],
    provider: str,
    model: str,
    feature: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: float,
    success: bool,
    error_message: str = "",
) -> None:
    if db is None:
        return
    try:
        log = APIUsageLog(
            workspace_id=workspace_id,
            provider=provider,
            model=model,
            feature=feature,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost_usd=_estimate_cost(model, prompt_tokens, completion_tokens),
            latency_ms=round(latency_ms, 2),
            success=success,
            error_message=error_message[:390],
        )
        db.add(log)
        db.commit()
    except Exception:
        db.rollback()


def generate_text(
    prompt: str,
    system_prompt: str = "You are DocuMind AI, an accurate, source-grounded document intelligence assistant.",
    temperature: float = 0.2,
    max_tokens: int = 2048,
    db: Optional[Session] = None,
    workspace_id: Optional[int] = None,
    feature: str = "general",
) -> LLMResponse:
    """Synchronous provider-independent LLM generation call."""
    s = get_settings()
    cfg = get_effective_config()
    provider = (cfg["llm_provider"] or "gemini").lower().strip()
    t0 = time.perf_counter()

    if provider == "gemini":
        api_key = (os.environ.get("GEMINI_API_KEY") or s.GEMINI_API_KEY or "").strip()
        model = cfg["gemini_model"]
        if not api_key:
            raise LLMConfigurationError(
                "GEMINI_API_KEY is missing. Set GEMINI_API_KEY in your .env file to enable AI generation."
            )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(url, headers={"x-goog-api-key": api_key, "Content-Type": "application/json"}, json=payload)
            latency_ms = (time.perf_counter() - t0) * 1000
            if resp.status_code == 429:
                msg = "Gemini API rate limit exceeded. Please retry in a few moments."
                _log_usage(db, workspace_id, provider, model, feature, 0, 0, latency_ms, False, msg)
                raise LLMAPIError(msg)
            if resp.status_code >= 400:
                detail = resp.text[:300]
                msg = f"Gemini API error ({resp.status_code}): {detail}"
                _log_usage(db, workspace_id, provider, model, feature, 0, 0, latency_ms, False, msg)
                raise LLMAPIError(msg)
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                msg = "Gemini returned no candidates (possibly filtered or unavailable model)."
                _log_usage(db, workspace_id, provider, model, feature, 0, 0, latency_ms, False, msg)
                raise LLMAPIError(msg)
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
            usage = data.get("usageMetadata") or {}
            pt = int(usage.get("promptTokenCount") or max(1, len(prompt) // 4))
            ct = int(usage.get("candidatesTokenCount") or max(1, len(text) // 4))
            _log_usage(db, workspace_id, provider, model, feature, pt, ct, latency_ms, True)
            return LLMResponse(
                text=text,
                provider=provider,
                model=model,
                prompt_tokens=pt,
                completion_tokens=ct,
                latency_ms=round(latency_ms, 2),
                estimated_cost_usd=_estimate_cost(model, pt, ct),
            )
        except httpx.TimeoutException:
            latency_ms = (time.perf_counter() - t0) * 1000
            msg = "Gemini API request timed out."
            _log_usage(db, workspace_id, provider, model, feature, 0, 0, latency_ms, False, msg)
            raise LLMAPIError(msg)
        except (LLMConfigurationError, LLMAPIError):
            raise
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000
            msg = f"Gemini API request failed: {exc}"
            _log_usage(db, workspace_id, provider, model, feature, 0, 0, latency_ms, False, msg)
            raise LLMAPIError(msg)

    if provider == "openai_compatible":
        api_key = (os.environ.get("OPENAI_API_KEY") or s.OPENAI_API_KEY or "").strip()
        model = cfg["openai_model"]
        base_url = cfg["openai_base_url"].rstrip("/")
        if not api_key:
            raise LLMConfigurationError(
                "OPENAI_API_KEY is missing. Set OPENAI_API_KEY in your .env file to enable AI generation."
            )
        url = f"{base_url}/chat/completions"
        payload = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
        }
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(url, headers=headers, json=payload)
            latency_ms = (time.perf_counter() - t0) * 1000
            if resp.status_code == 429:
                msg = "LLM API rate limit exceeded. Please retry shortly."
                _log_usage(db, workspace_id, provider, model, feature, 0, 0, latency_ms, False, msg)
                raise LLMAPIError(msg)
            if resp.status_code >= 400:
                msg = f"LLM API error ({resp.status_code}): {resp.text[:300]}"
                _log_usage(db, workspace_id, provider, model, feature, 0, 0, latency_ms, False, msg)
                raise LLMAPIError(msg)
            data = resp.json()
            text = data["choices"][0]["message"]["content"].strip()
            usage = data.get("usage") or {}
            pt = int(usage.get("prompt_tokens") or max(1, len(prompt) // 4))
            ct = int(usage.get("completion_tokens") or max(1, len(text) // 4))
            _log_usage(db, workspace_id, provider, model, feature, pt, ct, latency_ms, True)
            return LLMResponse(
                text=text,
                provider=provider,
                model=model,
                prompt_tokens=pt,
                completion_tokens=ct,
                latency_ms=round(latency_ms, 2),
                estimated_cost_usd=_estimate_cost(model, pt, ct),
            )
        except (LLMConfigurationError, LLMAPIError):
            raise
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000
            msg = f"OpenAI-compatible API failed: {exc}"
            _log_usage(db, workspace_id, provider, model, feature, 0, 0, latency_ms, False, msg)
            raise LLMAPIError(msg)

    raise LLMConfigurationError(
        "No LLM provider configured. Set LLM_PROVIDER to 'gemini' or 'openai_compatible' with a valid API key in .env."
    )


async def stream_text(
    prompt: str,
    system_prompt: str = "You are DocuMind AI, an accurate, source-grounded document intelligence assistant.",
    temperature: float = 0.2,
    max_tokens: int = 2048,
) -> AsyncGenerator[str, None]:
    """Stream text tokens from the active provider where supported."""
    s = get_settings()
    cfg = get_effective_config()
    provider = (cfg["llm_provider"] or "gemini").lower().strip()

    if provider == "gemini":
        api_key = (os.environ.get("GEMINI_API_KEY") or s.GEMINI_API_KEY or "").strip()
        model = cfg["gemini_model"]
        if not api_key:
            raise LLMConfigurationError(
                "GEMINI_API_KEY is missing. Set GEMINI_API_KEY in your .env file to enable AI chat."
            )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        async with httpx.AsyncClient(timeout=90.0) as client:
            async with client.stream(
                "POST",
                url,
                params={"alt": "sse"},
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
            ) as resp:
                if resp.status_code >= 400:
                    body = await resp.aread()
                    raise LLMAPIError(f"Gemini streaming error ({resp.status_code}): {body.decode('utf-8', 'ignore')[:260]}")
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    chunk_str = line[6:].strip()
                    if not chunk_str or chunk_str == "[DONE]":
                        continue
                    try:
                        obj = json.loads(chunk_str)
                        parts = obj.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        for p in parts:
                            t = p.get("text")
                            if t:
                                yield t
                    except Exception:
                        continue
        return

    # Fallback: single chunk from generate_text for other providers
    resp = generate_text(prompt, system_prompt=system_prompt, temperature=temperature, max_tokens=max_tokens)
    yield resp.text


def extract_json_from_text(text: str) -> Any:
    """Safely extract and parse JSON from an LLM response (handling markdown fences)."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Try locating outermost array or object
        for open_c, close_c in (("{", "}"), ("[", "]")):
            start = cleaned.find(open_c)
            end = cleaned.rfind(close_c)
            if start != -1 and end > start:
                return json.loads(cleaned[start : end + 1])
        raise
