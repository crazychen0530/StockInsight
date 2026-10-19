"""Read-only second-round pairing rehearsal with real local data and reverse rollback.

Uses a unique loopback stack and private CA. Never collects, migrates, updates the
production env, or removes any pre-existing container. Evidence stays under ignored data/.
"""

import argparse
import hashlib
import json
import os
import subprocess
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from rehearse_analysis_release import (
    DB_EVIDENCE,
    ROOT,
    compose_spec,
    identity,
    inspect,
    request,
    run,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-api", required=True)
    parser.add_argument("--candidate-proxy", required=True)
    parser.add_argument("--port", type=int, default=19443)
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    if not 19000 <= args.port <= 19999:
        parser.error("Use a dedicated loopback port between 19000 and 19999")
    args.candidate_api = json.loads(
        run("docker", "image", "inspect", args.candidate_api)
    )[0]["Id"]
    args.candidate_proxy = json.loads(
        run("docker", "image", "inspect", args.candidate_proxy)
    )[0]["Id"]
    os.umask(0o077)
    directory = (
        ROOT
        / "data/releases"
        / (
            "research-rehearsal-"
            + datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S")
        )
    )
    directory.mkdir(parents=True)
    previous_api, previous_proxy = (
        inspect("stockinsight-m6-api-1"),
        inspect("stockinsight-m6-proxy-1"),
    )
    previous = {
        name: identity(inspect(name))
        for name in ("stockinsight-m6-api-1", "stockinsight-m6-proxy-1")
    }
    spec = directory / "compose.json"
    command = [
        "docker",
        "compose",
        "-p",
        "si-research-" + directory.name[-6:],
        "-f",
        str(spec),
    ]
    ca = directory / "ca.crt"
    password = (ROOT / "secrets/production/preview_password").read_text().strip()
    origin = f"https://localhost:{args.port}"
    manifest = {"status": "running", "origin": origin, "stages": [], "checks": []}

    def save():
        (directory / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2)
        )

    def expect(path, status=200, **kw):
        actual, body = request(origin, ca, password, path, **kw)
        manifest["checks"].append(
            {"path": path.split("?")[0], "expected": status, "actual": actual}
        )
        assert actual == status, (path, actual, status)
        return body

    def evidence():
        return json.loads(
            run(
                *command,
                "exec",
                "-T",
                "candidate-api",
                "python",
                "/opt/entrypoint.py",
                "python",
                "-c",
                DB_EVIDENCE,
            )
        )

    def stage(label, api, proxy, research):
        spec.write_text(
            json.dumps(
                compose_spec(api, proxy, previous_api, previous_proxy, args.port)
            )
        )
        run(*command, "up", "-d", "--no-build", "--pull", "never")
        deadline = time.monotonic() + 60
        while True:
            try:
                ca.write_text(
                    run(
                        *command,
                        "exec",
                        "-T",
                        "candidate-proxy",
                        "cat",
                        "/data/caddy/pki/authorities/local/root.crt",
                    )
                )
                expect("/api/v1/stocks?page_size=1")
                break
            except (OSError, ValueError, AssertionError, subprocess.CalledProcessError):
                if time.monotonic() >= deadline:
                    raise TimeoutError("Candidate startup timeout") from None
                time.sleep(1)
        home = expect("/")
        expect("/", 401, authenticated=False)
        expect("/api/v1/system/source-policy", 403, method="POST")
        expect(
            "/api/v1/stocks/600519.SH/analysis?start_date=2026-01-01&end_date=2026-10-16"
        )
        raw = expect(
            "/api/v1/stocks/600519.SH/prices?start_date=2026-01-01&end_date=2026-10-16&limit=1000"
        )
        body = expect(
            "/api/v1/stocks/600519.SH/research?start_date=2026-01-01&end_date=2026-10-16",
            200 if research else 404,
        )
        if research:
            data = json.loads(body)
            assert (
                data["status"] == "no_data"
                and data["statistics"] is None
                and data["snapshot"] is None
            )
            expect(
                "/api/v1/stocks/600519.SH/research?start_date=2026-10-16&end_date=2026-01-01",
                422,
            )
            expect(
                "/api/v1/stocks/600519.SH/research?start_date=2026-01-01&end_date=2026-10-16&version=invalid",
                422,
            )
        result = {
            "stage": label,
            "api": api,
            "proxy": proxy,
            "home_sha256": hashlib.sha256(home).hexdigest(),
            "raw_sha256": hashlib.sha256(raw).hexdigest(),
        }
        manifest["stages"].append(result)
        save()
        return result

    try:
        initial = stage(
            "previous_pair", previous_api["Image"], previous_proxy["Image"], False
        )
        manifest["database_before"] = evidence()
        stage(
            "new_api_previous_frontend",
            args.candidate_api,
            previous_proxy["Image"],
            True,
        )
        paired = stage("new_pair", args.candidate_api, args.candidate_proxy, True)
        assert paired["raw_sha256"] == initial["raw_sha256"]
        assert paired["home_sha256"] != initial["home_sha256"], "Candidate frontend was not updated"
        if args.browser:
            run(
                "node",
                "frontend/scripts/browser-analysis-release.mjs",
                "--origin",
                origin,
                "--ca",
                str(ca),
                "--output",
                str(directory),
                "--research",
                "true",
            )
            manifest["browser"] = "passed"
        stage(
            "rollback_frontend_first", args.candidate_api, previous_proxy["Image"], True
        )
        restored = stage(
            "rollback_previous_pair",
            previous_api["Image"],
            previous_proxy["Image"],
            False,
        )
        assert (
            restored["home_sha256"] == initial["home_sha256"]
            and restored["raw_sha256"] == initial["raw_sha256"]
        )
        manifest["database_after"] = evidence()
        assert manifest["database_before"] == manifest["database_after"]
        assert previous == {name: identity(inspect(name)) for name in previous}
        manifest.update(
            status="passed", database_unchanged=True, production_pair_unchanged=True
        )
        save()
        print(
            "PASS research pair, real no-snapshot state, read-only DB and reverse rollback:",
            directory,
        )
    except subprocess.CalledProcessError as error:
        manifest["status"] = "failed"
        (directory / "failure.log").write_text(error.stderr or str(error))
        raise
    except Exception:
        manifest["status"] = "failed"
        raise
    finally:
        save()
        run(*command, "down", "--volumes")


if __name__ == "__main__":
    main()
