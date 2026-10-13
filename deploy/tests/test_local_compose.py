"""Validate development recovery configuration without a daemon or real secrets."""

import json
import os
import subprocess
from pathlib import Path


def test_scheduler_database_recovery_and_readiness():
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            "/dev/null",
            "-f",
            str(root / "compose.yaml"),
            "--profile",
            "automation",
            "config",
            "--format",
            "json",
        ],
        cwd=root,
        env={"PATH": os.environ["PATH"], "POSTGRES_PASSWORD": "fixture-only"},
        capture_output=True,
        text=True,
        check=True,
    )
    services = json.loads(result.stdout)["services"]
    assert services["db"]["restart"] == "unless-stopped"
    assert services["scheduler"]["restart"] == services["db"]["restart"]
    assert services["scheduler"]["depends_on"]["db"]["condition"] == "service_healthy"
    assert "pg_isready" in " ".join(services["db"]["healthcheck"]["test"])
    assert services["scheduler"]["profiles"] == ["automation"]
    assert services["scheduler"]["environment"]["PGHOST"] == "db"
    assert services["db"]["ports"][0]["host_ip"] == "127.0.0.1"
    assert services["db"]["volumes"][0]["source"] == "postgres_data"
