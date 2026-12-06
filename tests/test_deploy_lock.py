"""Exercise the deploy-lock Task script against controlled oc responses."""

import os
import subprocess
import textwrap
from pathlib import Path

import pytest


TASKS_FILE = Path(__file__).resolve().parents[1] / ".tekton" / "tasks.yaml"

OC_STUB = """#!/bin/sh
set -eu
case "$1" in
  create)
    count=$(cat "$LOCK_COUNT_FILE" 2>/dev/null || printf 0)
    count=$((count + 1))
    printf '%s' "$count" > "$LOCK_COUNT_FILE"
    if [ "$LOCK_SCENARIO" = "create-forbidden" ]; then
      echo 'Error from server (Forbidden): cannot create configmaps' >&2
      exit 1
    fi
    if [ "$count" -eq 1 ]; then
      echo 'Error from server (AlreadyExists): configmaps exists' >&2
      exit 1
    fi
    ;;
  get)
    if [ "$LOCK_SCENARIO" = "get-forbidden" ]; then
      echo 'Error from server (Forbidden): cannot get configmaps' >&2
      exit 1
    fi
    # Simulate the previous holder releasing its ConfigMap before get.
    ;;
  *)
    echo "Unexpected oc command: $1" >&2
    exit 1
    ;;
esac
"""


def acquire_script():
    """Extract the real Task script so the test exercises deployed logic."""
    content = TASKS_FILE.read_text(encoding="utf-8")
    task = content.split("  name: orders-acquire-deploy-lock\n", 1)[1].split("\n---\n", 1)[0]
    return textwrap.dedent(task.split("      script: |\n", 1)[1])


def run_with_stub(tmp_path, scenario):
    """Run the acquire script with an oc stub and no real cluster."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    oc_stub = bin_dir / "oc"
    oc_stub.write_text(OC_STUB, encoding="utf-8")
    oc_stub.chmod(0o755)
    sleep_stub = bin_dir / "sleep"
    sleep_stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep_stub.chmod(0o755)
    count_file = tmp_path / "create-count"
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "RUN_NAME": "cd-pipeline-run-test",
        "LOCK_COUNT_FILE": str(count_file),
        "LOCK_SCENARIO": scenario,
        "TMPDIR": str(tmp_path),
    }
    result = subprocess.run(
        ["sh", "-c", acquire_script()],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    return result, count_file.read_text(encoding="utf-8")


def test_lock_handoff_retries_missing_holder(tmp_path):
    """AlreadyExists followed by a missing holder must retry and acquire."""
    result, count = run_with_stub(tmp_path, "handoff")
    assert result.returncode == 0, result.stderr
    assert count == "2"


@pytest.mark.parametrize("scenario", ["create-forbidden", "get-forbidden"])
def test_lock_api_errors_fail_visibly(tmp_path, scenario):
    """Forbidden on either API operation must not be treated as contention."""
    result, count = run_with_stub(tmp_path, scenario)
    assert result.returncode != 0
    assert "Forbidden" in result.stderr
    assert count == "1"
