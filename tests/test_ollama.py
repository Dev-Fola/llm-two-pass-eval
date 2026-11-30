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
    assert "Local model: not run yet" in section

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
