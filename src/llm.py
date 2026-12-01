"""Minimal LLM clients: Gemini over REST, a local model through Ollama, and a deterministic mock for tests."""
from __future__ import annotations

import json
import os
import random
import time

import requests

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_DEFAULT_MODEL = "gemini-3.1-flash-lite"
GROQ_BASE = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"
OLLAMA_DEFAULT_HOST = "http://localhost:11434"
OLLAMA_DEFAULT_MODEL = "qwen2.5:7b"


class LLMError(RuntimeError):
    pass


class GeminiClient:
    """Calls the Gemini API generateContent endpoint. Works on the free tier."""

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 min_interval: float = 6.0, max_retries: int = 6):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise LLMError("GEMINI_API_KEY is not set. Copy .env.example to .env and add your key.")
        self.model = model or os.environ.get("GEMINI_MODEL", GEMINI_DEFAULT_MODEL)
        self.json_mode = True  # turned off automatically for models that reject it
        self.timeout = 300.0  # seconds per call; larger models on a busy free tier can be slow
        self.min_interval = min_interval  # seconds between calls, to respect free-tier limits
        self.max_retries = max_retries
        self._last_call = 0.0

    def _headers(self) -> dict:
        return {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

    def list_models(self) -> list[str]:
        r = requests.get(f"{GEMINI_BASE}/models", headers=self._headers(), timeout=30)
        r.raise_for_status()
        return [m["name"].removeprefix("models/") for m in r.json().get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])]

    def generate(self, prompt: str) -> dict:
        url = f"{GEMINI_BASE}/models/{self.model}:generateContent"
        delay = 10.0
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            config = {"temperature": 0}
            if self.json_mode:
                config["responseMimeType"] = "application/json"
            body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": config}
            start = time.time()
            print(f"  calling {self.model}...", flush=True)
            try:
                r = requests.post(url, headers=self._headers(), json=body, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError) as e:
                # A slow or dropped response is usually the same overload as a 503: wait and retry
                self._last_call = time.time()
                kind = "no answer within %.0fs" % self.timeout if isinstance(e, requests.Timeout) else "connection dropped"
                print(f"  {kind}; waiting {delay:.0f}s, retry {attempt + 1}/{self.max_retries}", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 120)
                continue
            self._last_call = time.time()
            if r.status_code in (429, 500, 502, 503, 504):
                reason = "rate limit or quota reached" if r.status_code == 429 else "Gemini server busy"
                print(f"  {reason} (HTTP {r.status_code}); waiting {delay:.0f}s, retry {attempt + 1}/{self.max_retries}"
                      f"\n  detail: {r.text[:200].strip()}", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 120)
                continue
            if r.status_code == 400 and self.json_mode and "json" in r.text.lower():
                # Some models (Gemma among them) don't support JSON mode. The prompt already asks
                # for JSON only, and the scorer strips code fences, so retry without it.
                print(f"  {self.model} doesn't support JSON mode; continuing without it", flush=True)
                self.json_mode = False
                continue
            if r.status_code != 200:
                raise LLMError(f"Gemini returned {r.status_code}: {r.text[:300]}")
            data = r.json()
            try:
                # Skip any "thought" parts some models return, and keep only the answer
                text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]
                               if not p.get("thought"))
            except (KeyError, IndexError) as e:
                raise LLMError(f"Unexpected response shape: {str(data)[:300]}") from e
            usage = data.get("usageMetadata", {})
            return {
                "text": text,
                "latency_s": round(time.time() - start, 2),
                "input_tokens": usage.get("promptTokenCount", 0),
                "output_tokens": usage.get("candidatesTokenCount", 0),
                "model": self.model,
            }
        raise LLMError(f"Gave up after {self.max_retries} retries (rate limits, timeouts or server errors). "
                       "Run the same command again later; finished claims are kept.")


class GroqClient:
    """Calls an open model on Groq's free tier (https://console.groq.com) through its OpenAI-compatible API.

    Same settings as the Gemini run: temperature 0 and JSON output. For gpt-oss models, reasoning
    effort is set to low so each call stays well inside the free tier's tokens-per-minute limit.
    """

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 min_interval: float = 3.0, max_retries: int = 6):
        self.api_key = api_key or os.environ.get("GROQ_API_KEY")
        if not self.api_key:
            raise LLMError("GROQ_API_KEY is not set. Create a free key at console.groq.com "
                           "(API Keys) and add a line GROQ_API_KEY=your_key to your .env file.")
        self.model = model or os.environ.get("GROQ_MODEL", GROQ_DEFAULT_MODEL)
        self.json_mode = True
        self.timeout = 300.0
        self.min_interval = min_interval
        self.max_retries = max_retries
        self._last_call = 0.0

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def list_models(self) -> list[str]:
        r = requests.get(f"{GROQ_BASE}/models", headers=self._headers(), timeout=30)
        if r.status_code != 200:
            raise LLMError(f"Groq returned {r.status_code}: {r.text[:300]}")
        return sorted(m["id"] for m in r.json().get("data", []))

    def generate(self, prompt: str) -> dict:
        delay = 10.0
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            body = {"model": self.model, "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0}
            if self.json_mode:
                body["response_format"] = {"type": "json_object"}
            if "gpt-oss" in self.model:
                body["reasoning_effort"] = "low"
            start = time.time()
            print(f"  calling {self.model} on Groq...", flush=True)
            try:
                r = requests.post(f"{GROQ_BASE}/chat/completions", headers=self._headers(),
                                  json=body, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError):
                self._last_call = time.time()
                print(f"  no answer or connection dropped; waiting {delay:.0f}s, "
                      f"retry {attempt + 1}/{self.max_retries}", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 120)
                continue
            self._last_call = time.time()
            if r.status_code in (429, 500, 502, 503, 504):
                try:
                    pause = float(r.headers.get("retry-after", delay))
                except ValueError:
                    pause = delay
                pause = min(max(pause, 1.0), 120)
                reason = "rate limit reached" if r.status_code == 429 else "Groq server busy"
                print(f"  {reason} (HTTP {r.status_code}); waiting {pause:.0f}s, "
                      f"retry {attempt + 1}/{self.max_retries}\n  detail: {r.text[:200].strip()}", flush=True)
                time.sleep(pause)
                delay = min(delay * 2, 120)
                continue
            if r.status_code == 400 and self.json_mode and ("json" in r.text.lower()
                                                            or "response_format" in r.text):
                # JSON mode can be refused (unsupported, or the output failed its JSON check).
                # The prompt already asks for JSON only and the scorer is lenient, so retry without it.
                print(f"  JSON mode refused ({r.text[:120].strip()}); continuing without it", flush=True)
                self.json_mode = False
                continue
            if r.status_code != 200:
                raise LLMError(f"Groq returned {r.status_code}: {r.text[:300]}")
            data = r.json()
            try:
                text = data["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, TypeError) as e:
                raise LLMError(f"Unexpected response shape: {str(data)[:300]}") from e
            usage = data.get("usage", {})
            return {
                "text": text,
                "latency_s": round(time.time() - start, 2),
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
                "model": self.model,
            }
        raise LLMError(f"Gave up after {self.max_retries} retries (rate limits, timeouts or server "
                       "errors). Run the same command again later; finished claims are kept.")


class OllamaClient:
    """Calls a model running locally in Ollama (https://ollama.com). Free: no API key, no per-call cost.

    Uses the same settings as the Gemini run: temperature 0 and JSON output. The context window is
    raised to 8,192 tokens because Ollama's default is small enough to silently cut off the audit
    prompt, which includes the whole draft.
    """

    def __init__(self, model: str | None = None, host: str | None = None,
                 num_ctx: int = 8192, timeout: float = 900.0):
        self.model = model or os.environ.get("OLLAMA_MODEL", OLLAMA_DEFAULT_MODEL)
        self.host = (host or os.environ.get("OLLAMA_HOST") or OLLAMA_DEFAULT_HOST).rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host
        self.num_ctx = num_ctx
        self.timeout = timeout  # local models on a CPU can take minutes per call

    def _request(self, method: str, path: str, **kw):
        try:
            r = requests.request(method, f"{self.host}{path}", timeout=kw.pop("timeout", 30), **kw)
        except requests.ConnectionError as e:
            raise LLMError(f"Can't reach Ollama at {self.host}. Is it running? Start the Ollama app "
                           "(or run `ollama serve`) and try again.") from e
        except requests.Timeout as e:
            raise LLMError(f"Ollama took longer than {self.timeout:.0f}s to answer. A smaller model "
                           "(for example llama3.2:3b) will be faster on this machine.") from e
        return r

    def list_models(self) -> list[str]:
        r = self._request("GET", "/api/tags")
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]

    def generate(self, prompt: str) -> dict:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0, "seed": 0, "num_ctx": self.num_ctx},
        }
        start = time.time()
        print(f"  calling {self.model} on Ollama...", flush=True)
        r = self._request("POST", "/api/chat", json=body, timeout=self.timeout)
        if r.status_code == 404:
            raise LLMError(f"Ollama doesn't have the model '{self.model}'. Download it with: "
                           f"ollama pull {self.model}")
        if r.status_code != 200:
            raise LLMError(f"Ollama returned {r.status_code}: {r.text[:300]}")
        data = r.json()
        try:
            text = data["message"]["content"]
        except (KeyError, TypeError) as e:
            raise LLMError(f"Unexpected response shape: {str(data)[:300]}") from e
        prompt_tokens = data.get("prompt_eval_count", 0)
        if prompt_tokens and prompt_tokens >= self.num_ctx:
            raise LLMError(f"The prompt filled the whole {self.num_ctx}-token context window, so Ollama "
                           "may have cut it off. Re-run with a larger --num-ctx.")
        return {
            "text": text,
            "latency_s": round(time.time() - start, 2),
            "input_tokens": prompt_tokens,
            "output_tokens": data.get("eval_count", 0),
            "model": self.model,
        }


class MockClient:
    """Deterministic stand-in for tests and dry runs. No network, no cost.

    The 'drafter' copies the ground truth but injects typical LLM mistakes
    (a missed item, an arithmetic slip, a hallucinated item). The 'auditor'
    fixes most of them. This exercises the pipeline and scoring end to end;
    it says nothing about real model quality.
    """

    model = "mock"

    def __init__(self, claims_by_id: dict, seed: int = 7):
        self.claims = claims_by_id
        self.rng = random.Random(seed)

    def generate(self, prompt: str) -> dict:
        claim_id = next(cid for cid in self.claims if self._mentions(prompt, cid))
        truth = json.loads(json.dumps(self.claims[claim_id]["ground_truth"]))
        is_audit = "DRAFT" in prompt
        error_rate = 0.15 if is_audit else 0.6
        d = truth["discrepancies"]
        if d and self.rng.random() < error_rate:
            d.pop(self.rng.randrange(len(d)))
        if d and self.rng.random() < error_rate:
            d[0]["difference"] = round(d[0]["difference"] * 1.1, 2)
        if self.rng.random() < error_rate / 2:
            d.append({"code": "FAKE-ITM", "type": "missing", "contractor_amount": 100.0,
                      "adjuster_amount": 0.0, "difference": 100.0})
        truth["total_difference"] = round(sum(x["difference"] for x in d), 2)
        if self.rng.random() < error_rate / 2:
            truth["total_difference"] = round(truth["total_difference"] + 50, 2)
        return {"text": json.dumps(truth), "latency_s": 0.0, "input_tokens": len(prompt) // 4,
                "output_tokens": 200, "model": "mock"}

    def _mentions(self, prompt: str, claim_id: str) -> bool:
        # The mock identifies the claim by its first contractor line, which is unique per claim.
        first = self.claims[claim_id]["contractor_estimate"][0]
        return f"{first['code']} | {first['description']} | {first['unit']} | {first['qty']} |" in prompt
