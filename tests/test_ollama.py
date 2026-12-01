"""Ollama support, tested against a simulated Ollama server (no real model, no network)."""
import csv
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from compare_models import END, START, update_summary  # noqa: E402
from llm import LLMError, MockClient, OllamaClient  # noqa: E402


class FakeOllama(BaseHTTPRequestHandler):
    """Answers like Ollama's /api/chat and /api/tags, using the mock model's answers."""
    mock = None
    requests_seen = []
    models = ["qwen2.5:7b"]

    def log_message(self, *a):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self._send(200, {"models": [{"name": m} for m in self.models]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.requests_seen.append(req)
        if req["model"] not in self.models:
            return self._send(404, {"error": f"model '{req['model']}' not found"})
        answer = self.mock.generate(req["messages"][0]["content"])
        self._send(200, {"model": req["model"], "message": {"role": "assistant", "content": answer["text"]},
                         "prompt_eval_count": answer["input_tokens"], "eval_count": 180, "done": True})


@pytest.fixture
def claims(tmp_path):
    path = tmp_path / "claims.json"
    subprocess.run([sys.executable, str(ROOT / "src/generate_claims.py"), "--n", "4", "--out", str(path)],
                   check=True, capture_output=True)
    return path


@pytest.fixture
def server(claims):
    FakeOllama.mock = MockClient({c["claim_id"]: c for c in json.loads(claims.read_text())})
    FakeOllama.requests_seen = []
    httpd = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_request_uses_same_settings_as_gemini_run(server):
    c = OllamaClient(model="qwen2.5:7b", host=server)
    from prompts import draft_prompt
    result = c.generate(draft_prompt(next(iter(FakeOllama.mock.claims.values()))))
    req = FakeOllama.requests_seen[-1]
    assert req["format"] == "json" and req["stream"] is False
    assert req["options"]["temperature"] == 0
    assert req["options"]["num_ctx"] >= 8192
    assert result["model"] == "qwen2.5:7b" and result["output_tokens"] == 180
    json.loads(result["text"])


def test_list_models(server):
    assert OllamaClient(host=server).list_models() == ["qwen2.5:7b"]


def test_clear_error_when_ollama_not_running():
    with pytest.raises(LLMError, match="Is it running"):
        OllamaClient(host=f"http://127.0.0.1:{free_port()}").generate("hi")


def test_clear_error_when_model_not_pulled(server):
    with pytest.raises(LLMError, match="ollama pull llama3.2:3b"):
        OllamaClient(model="llama3.2:3b", host=server).generate("hi")


def test_full_run_through_ollama(server, claims, tmp_path):
    out = tmp_path / "out"
    env = dict(os.environ, OLLAMA_HOST=server)
    subprocess.run([sys.executable, str(ROOT / "src/run_eval.py"), "--provider", "ollama",
                    "--model", "qwen2.5:7b", "--claims", str(claims), "--out", str(out)],
                   check=True, env=env, capture_output=True)
    rows = list(csv.DictReader(open(out / "results.csv")))
    assert len(rows) == 8 and {r["model"] for r in rows} == {"qwen2.5:7b"}
    # ':' isn't allowed in Windows folder names, so the cache folder uses a safe name
    assert len(list((out / "raw" / "qwen2.5-7b").glob("*.json"))) == 8


def test_comparison_section(tmp_path):
    results = tmp_path / "results"
    results.mkdir()
    shutil.copy(ROOT / "results" / "results.csv", results / "results.csv")
    (results / "SUMMARY.md").write_text("# Results\n\nexisting table\n")

    section = update_summary(results)
    assert "Second model: not run yet" in section

    local = results / "ollama-qwen2.5-7b"
    local.mkdir()
    rows = list(csv.DictReader(open(ROOT / "results" / "results.csv")))
    with open(local / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(dict(r, model="qwen2.5:7b") for r in rows)

    section = update_summary(results)
    update_summary(results)  # running twice must not duplicate the section
    text = (results / "SUMMARY.md").read_text()
    assert text.startswith("# Results\n\nexisting table")
    assert text.count(START) == 1 and text.count(END) == 1
    assert "qwen2.5:7b<br>(Ollama, on my machine)" in section
    assert "gemini-3.1-flash-lite<br>(Gemini API free tier)" in section
    assert "not run yet" not in section


class FakeGemini(BaseHTTPRequestHandler):
    """Rejects JSON mode the way models without it do, then answers normally."""
    bodies = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeGemini.bodies.append(body)
        if "responseMimeType" in body["generationConfig"]:
            code, payload = 400, {"error": {"message": "JSON mode is not enabled for models/gemma-4-31b-it"}}
        else:
            code, payload = 200, {"candidates": [{"content": {"parts": [
                {"text": "thinking about it", "thought": True},
                {"text": '```json\n{"discrepancies": [], "total_difference": 0}\n```'}]}}],
                "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 10}}
        out = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def test_gemini_api_model_without_json_mode(monkeypatch):
    import llm
    from scoring import parse_report

    httpd = HTTPServer(("127.0.0.1", 0), FakeGemini)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(llm, "GEMINI_BASE", f"http://127.0.0.1:{httpd.server_port}")
    try:
        c = llm.GeminiClient(api_key="test", model="gemma-4-31b-it", min_interval=0)
        result = c.generate("prompt")
    finally:
        httpd.shutdown()
    assert c.json_mode is False
    assert "responseMimeType" not in FakeGemini.bodies[-1]["generationConfig"]
    assert "thinking" not in result["text"]          # thought parts are dropped
    assert parse_report(result["text"]) == {"discrepancies": [], "total_difference": 0}


def test_each_model_gets_its_own_results_folder():
    from run_eval import default_out
    assert default_out("gemini", "gemini-3.1-flash-lite") == ROOT / "results"
    assert default_out("gemini", "gemma-4-31b-it") == ROOT / "results" / "gemini-gemma-4-31b-it"
    assert default_out("ollama", "qwen2.5:7b") == ROOT / "results" / "ollama-qwen2.5-7b"
    assert default_out("gemini", "x", mock=True) == ROOT / "results-mock"


def test_comparison_includes_gemini_api_models(tmp_path):
    results = tmp_path / "results"
    (results / "gemini-gemma-4-31b-it").mkdir(parents=True)
    shutil.copy(ROOT / "results" / "results.csv", results / "results.csv")
    rows = list(csv.DictReader(open(ROOT / "results" / "results.csv")))
    with open(results / "gemini-gemma-4-31b-it" / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(dict(r, model="gemma-4-31b-it") for r in rows)
    section = update_summary(results)
    assert "gemma-4-31b-it<br>(Gemini API free tier)" in section
    assert "Second model: not run yet" not in section


def test_gemini_retries_after_timeout(monkeypatch):
    import llm
    import requests as rq

    calls = []

    class Ok:
        status_code = 200
        text = ""

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": '{"discrepancies": []}'}]}}]}

    def fake_post(*a, **kw):
        calls.append(kw["timeout"])
        if len(calls) == 1:
            raise rq.ReadTimeout("slow")
        return Ok()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    c = llm.GeminiClient(api_key="test", model="gemma-4-31b-it", min_interval=0)
    assert c.generate("prompt")["text"] == '{"discrepancies": []}'
    assert len(calls) == 2


class FakeGroq(BaseHTTPRequestHandler):
    """OpenAI-compatible chat endpoint: rate-limits the first call, then answers."""
    bodies = []

    def log_message(self, *a):
        pass

    def _send(self, code, payload, headers=None):
        out = json.dumps(payload).encode()
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):
        self._send(200, {"data": [{"id": "openai/gpt-oss-120b"}, {"id": "llama-3.3-70b-versatile"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeGroq.bodies.append(body)
        if len(FakeGroq.bodies) == 1:
            return self._send(429, {"error": {"message": "Rate limit reached"}}, {"retry-after": "1"})
        self._send(200, {"choices": [{"message": {"content": '{"discrepancies": []}'}}],
                         "usage": {"prompt_tokens": 1200, "completion_tokens": 300}})


def test_groq_client(monkeypatch):
    import llm

    FakeGroq.bodies = []
    httpd = HTTPServer(("127.0.0.1", 0), FakeGroq)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(llm, "GROQ_BASE", f"http://127.0.0.1:{httpd.server_port}")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    try:
        c = llm.GroqClient(api_key="test", min_interval=0)
        assert c.list_models() == ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"]
        result = c.generate("Return JSON")
    finally:
        httpd.shutdown()
    body = FakeGroq.bodies[-1]
    assert len(FakeGroq.bodies) == 2                      # retried after the 429
    assert body["model"] == "openai/gpt-oss-120b" and body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}
    assert body["reasoning_effort"] == "low"
    assert result["input_tokens"] == 1200 and result["output_tokens"] == 300


def test_groq_needs_key(monkeypatch):
    import llm
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(LLMError, match="console.groq.com"):
        llm.GroqClient()


def test_groq_results_folder_and_label(tmp_path):
    from compare_models import where_label
    from run_eval import default_out
    assert default_out("groq", "openai/gpt-oss-120b") == ROOT / "results" / "groq-openai-gpt-oss-120b"
    assert where_label("groq-openai-gpt-oss-120b") == "Groq free tier"
