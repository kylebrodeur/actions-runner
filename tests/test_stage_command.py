"""The `command` stage mode: a deterministic shell step, no route, no token."""

from __future__ import annotations

import json

import pytest
from helpers import write_config

from runner.stages import execute_stage
from runner.worklog import Worklog

CONFIG = """
version: 1
pipeline:
  greet:
    agents: [local]
    mode: command
    command: "echo hello"
  where:
    agents: [local]
    mode: command
    command: "pwd"
  noisy:
    agents: [local]
    mode: command
    command: "echo out; echo oops >&2"
  failing:
    agents: [local]
    mode: command
    command: "echo partial; echo bad-thing >&2; exit 3"
  nocommand:
    agents: [local]
    mode: command
  argv:
    agents: [local]
    mode: command
    command: ["echo", "hi"]
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    # No fake endpoint, no agent_routes, no token env: the stage needs none.
    monkeypatch.delenv("RUNNER_TOKEN", raising=False)
    cfg = write_config(tmp_path, CONFIG)
    wl = Worklog({"logging": {"worklog": "w.jsonl", "artifacts": "art/"}}, tmp_path, slug="p")
    return cfg, wl, tmp_path


def _records(tmp_path):
    return [json.loads(line) for line in (tmp_path / "w.jsonl").read_text().splitlines()]


def test_command_stage_runs_without_route_or_token(env):
    cfg, wl, _ = env
    results = execute_stage(cfg, "", wl, cfg.stages["greet"])
    assert results["local"]["content"].strip() == "hello"
    assert results["local"]["returncode"] == 0


def test_command_stage_writes_stdout_artifact(env):
    cfg, wl, tmp_path = env
    execute_stage(cfg, "", wl, cfg.stages["greet"])
    art = tmp_path / "art" / "p" / "greet-local.md"
    assert art.read_text().strip() == "hello"


def test_command_stage_honors_output_names(env):
    cfg, wl, tmp_path = env
    execute_stage(cfg, "", wl, cfg.stages["greet"], output_names={"local": "custom.txt"})
    assert (tmp_path / "art" / "p" / "custom.txt").read_text().strip() == "hello"


def test_command_stage_appends_stderr_when_present(env):
    cfg, wl, _ = env
    results = execute_stage(cfg, "", wl, cfg.stages["noisy"])
    content = results["local"]["content"]
    assert "out" in content
    assert "oops" in content


def test_command_stage_worklog_record_shape(env):
    cfg, wl, tmp_path = env
    execute_stage(cfg, "", wl, cfg.stages["greet"])
    (rec,) = [r for r in _records(tmp_path) if r.get("event") == "greet"]
    assert rec["agent"] == "local"
    assert rec["mode"] == "command"
    assert rec["returncode"] == 0
    assert rec["content_len"] == len("hello\n")
    assert isinstance(rec["elapsed_seconds"], float)
    assert "reasoning_len" not in rec
    assert "finish" not in rec


def test_command_stage_runs_in_config_root(env):
    cfg, wl, tmp_path = env
    results = execute_stage(cfg, "", wl, cfg.stages["where"])
    assert results["local"]["content"].strip() == str(tmp_path.resolve())


def test_command_stage_nonzero_exit_fails_with_stderr_and_code(env):
    cfg, wl, _ = env
    with pytest.raises(SystemExit) as exc:
        execute_stage(cfg, "", wl, cfg.stages["failing"])
    msg = str(exc.value)
    assert "bad-thing" in msg
    assert "3" in msg


def test_command_stage_nonzero_exit_is_still_observable(env):
    cfg, wl, tmp_path = env
    with pytest.raises(SystemExit):
        execute_stage(cfg, "", wl, cfg.stages["failing"])
    (rec,) = [r for r in _records(tmp_path) if r.get("event") == "failing"]
    assert rec["returncode"] == 3
    assert (tmp_path / "art" / "p" / "failing-local.md").exists()


def test_command_stage_requires_command_key(env):
    cfg, wl, _ = env
    with pytest.raises(SystemExit, match="needs a string `command:`"):
        execute_stage(cfg, "", wl, cfg.stages["nocommand"])


def test_command_stage_rejects_non_string_command(env):
    cfg, wl, _ = env
    with pytest.raises(SystemExit, match="needs a string `command:`"):
        execute_stage(cfg, "", wl, cfg.stages["argv"])
