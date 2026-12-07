"""Model adapters ("brains"). Each answers: system prompt + user message + JSON schema -> JSON.

- AnthropicBrain: the Anthropic Messages API (your own key).
- ClaudeCodeBrain: the Claude Code CLI in print mode (your Claude login). Used for the published runs.
- ReplayBrain: serves outputs saved by an earlier run, by key. No network, no key: the tests, CI,
  `make eval` and the demo use it, and every replay re-checks that the clinic system ends in the
  same state as in the original run.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import RESULTS_DIR

# USD per 1M tokens (input, output). Source: Anthropic pricing page, checked 2026-12-07.
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}
CLI_ALIASES = {"claude-sonnet-5-5": "sonnet", "claude-haiku-5-5": "haiku", "claude-opus-5-5": "opus"}


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_s: float = 0.0
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "cost_usd": round(self.cost_usd, 6), "latency_s": round(self.latency_s, 3), **self.extra}


class BrainError(RuntimeError):
    pass


class Brain:
    name = "base"
    model = ""

    def complete_json(self, system: str, user: str, schema: dict, key: str | None = None) -> tuple[dict, Usage]:
        raise NotImplementedError


def cost(model: str, inp: int, out: int) -> float:
    pin, pout = PRICES.get(model, (0.0, 0.0))
    return inp / 1e6 * pin + out / 1e6 * pout


class AnthropicBrain(Brain):
    name = "anthropic-api"

    def __init__(self, model: str = "claude-haiku-5-5", max_tokens: int = 2000):
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise BrainError("pip install 'clinic-voice-receptionist[api]' to use the API adapter") from e
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise BrainError("ANTHROPIC_API_KEY is not set (see .env.example)")
        self.client = anthropic.Anthropic()
        self.model = model
        self.max_tokens = max_tokens

    def complete_json(self, system, user, schema, key=None):
        t0 = time.monotonic()
        resp = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
        text = next(b.text for b in resp.content if b.type == "text")
        u = resp.usage
        inp = u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
        return json.loads(text), Usage(inp, u.output_tokens, cost(self.model, inp, u.output_tokens),
                                       time.monotonic() - t0)


class ClaudeCodeBrain(Brain):
    """`claude -p` with tools off and our own system prompt.

    The CLI reports the API-equivalent cost of each call, which is what we record.
    `latency_s` is wall time including starting the CLI process; `api_s` is the CLI's own
    measure of time spent waiting for the model.
    """

    name = "claude-code-cli"

    def __init__(self, model: str = "claude-haiku-5-5", timeout_s: int = 180, binary: str | None = None):
        self.model = model
        self.timeout_s = timeout_s
        self.binary = binary or shutil.which("claude") or "claude"

    def complete_json(self, system, user, schema, key=None):
        cmd = [self.binary, "-p", "--model", CLI_ALIASES.get(self.model, self.model), "--system-prompt", system,
               "--tools", "", "--output-format", "json", "--json-schema", json.dumps(schema),
               "--no-session-persistence", "--strict-mcp-config"]
        env = {k: os.environ[k] for k in ("HOME", "PATH", "USER", "LANG") if k in os.environ}
        last_err = None
        for attempt in range(3):
            t0 = time.monotonic()
            try:
                proc = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=self.timeout_s,
                                      env=env)
            except subprocess.TimeoutExpired:
                last_err = BrainError(f"timeout after {self.timeout_s}s")
                time.sleep(2 + attempt * 3)
                continue
            latency = time.monotonic() - t0
            try:
                out = json.loads(proc.stdout)
            except json.JSONDecodeError:
                last_err = BrainError(f"CLI returned non-JSON: {proc.stdout[:200]} {proc.stderr[:200]}")
                time.sleep(2 + attempt * 3)
                continue
            if out.get("is_error"):
                last_err = BrainError(f"CLI error: {str(out.get('result'))[:200]}")
                time.sleep(2 + attempt * 3)
                continue
            data = out.get("structured_output")
            if data is None:
                data = _parse_json_text(out.get("result", ""))
            u = out.get("usage", {})
            inp = (u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                   + u.get("cache_creation_input_tokens", 0))
            return data, Usage(inp, u.get("output_tokens", 0), float(out.get("total_cost_usd") or 0.0), latency,
                               {"api_s": round((out.get("duration_api_ms") or 0) / 1000, 3)})
        raise last_err or BrainError("CLI failed")


def _parse_json_text(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise BrainError(f"no JSON object in model output: {text[:200]}")
    return json.loads(text[start:end + 1])


class ReplayBrain(Brain):
    """Serves saved outputs. `key` identifies the exact model call (call id / role / step)."""

    name = "replay"

    def __init__(self, run: str, base: Path | None = None):
        self.dir = (base or RESULTS_DIR / "runs") / run
        if not self.dir.exists():
            raise BrainError(f"no saved run {run} in {self.dir.parent}")
        meta = self.dir / "run.json"
        self.meta = json.loads(meta.read_text("utf-8")) if meta.exists() else {}
        self.model = self.meta.get("agent_model", "replay")
        self._cache: dict[str, dict] = {}

    def _load(self, call_id: str) -> dict:
        if call_id not in self._cache:
            p = self.dir / f"{call_id}.json"
            if not p.exists():
                raise BrainError(f"no saved call {call_id} in {self.dir}")
            rec = json.loads(p.read_text("utf-8"))
            self._cache[call_id] = {m["key"]: m for m in rec.get("model_calls", [])}
        return self._cache[call_id]

    def complete_json(self, system, user, schema, key=None):
        if not key:
            raise BrainError("ReplayBrain needs a key")
        call_id = key.split("/", 1)[0]
        saved = self._load(call_id).get(key)
        if saved is None:
            raise BrainError(f"no saved model output for {key}")
        u = saved.get("usage", {})
        return saved["raw"], Usage(u.get("input_tokens", 0), u.get("output_tokens", 0), u.get("cost_usd", 0.0),
                                   u.get("latency_s", 0.0), {"api_s": u.get("api_s", 0.0)})


def make_brain(kind: str, model: str | None = None, run: str | None = None) -> Brain:
    kind = kind.lower()
    if kind in ("api", "anthropic"):
        return AnthropicBrain(model or "claude-haiku-5-5")
    if kind in ("cli", "claude-code"):
        return ClaudeCodeBrain(model or "claude-haiku-5-5")
    if kind == "replay":
        if not run:
            raise BrainError("replay needs --replay-from <run>")
        return ReplayBrain(run)
    raise ValueError(f"unknown brain: {kind}")
