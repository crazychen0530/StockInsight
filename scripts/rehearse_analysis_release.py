"""Rehearse paired images against local real data, without updating existing services.

Creates only a unique Compose project on loopback, reuses si_api read-only credentials,
uses an independent temporary CA, and always removes its own containers/network.
No migration, collection, public tunnel, production env update, or remote Git action.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SOURCE_API = "stockinsight-m6-api-1"
SOURCE_PROXY = "stockinsight-m6-proxy-1"


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True, stderr=subprocess.PIPE)


def inspect(name):
    return json.loads(run("docker", "inspect", name))[0]


def identity(value):
    return {
        "id": value["Id"],
        "image": value["Image"],
        "started_at": value["State"]["StartedAt"],
    }


def mount_source(container, target):
    matches = [row for row in container["Mounts"] if row["Destination"] == target]
    if len(matches) != 1 or matches[0]["RW"]:
        raise ValueError("Expected one read-only source mount")
    return matches[0]["Source"]


def request(origin, ca, password, path, *, method="GET", authenticated=True):
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(ca))),
    )
    headers = {}
    if authenticated:
        headers["Authorization"] = (
            "Basic " + base64.b64encode(f"preview:{password}".encode()).decode()
        )
    req = urllib.request.Request(origin + path, headers=headers, method=method)
    try:
        response = opener.open(req, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, response.read()


def compose_spec(api_image, proxy_image, original_api, original_proxy, port):
    if type(port) is not int or not 19000 <= port <= 19999:
        raise ValueError("Rehearsal port must be in 19000..19999")
    env = dict(value.split("=", 1) for value in original_api["Config"]["Env"])
    if env.get("PGUSER") != "si_api" or env.get("APP_ENV") != "production":
        raise ValueError("Expected production read-only API role")
    database_networks = [
        name
        for name in original_api["NetworkSettings"]["Networks"]
        if name.endswith("_database")
    ]
    if len(database_networks) != 1:
        raise ValueError("Expected one private database network")
    allowed = (
        "APP_ENV",
        "APP_TIMEZONE",
        "PGHOST",
        "PGPORT",
        "PGUSER",
        "PGDATABASE",
        "PGPASSWORD_FILE",
        "SOURCE_POLICY_DIRECTORY",
    )
    environment = {name: env[name] for name in allowed if name in env}
    environment.update(
        ANALYSIS_CALENDAR_PATH="/config/analysis/calendars/sse_szse_2026.json",
        ANALYSIS_HALTS_PATH="/config/analysis/calendars/stock_halts.json",
    )
    common = {
        "read_only": True,
        "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges:true"],
        "restart": "no",
        "logging": {
            "driver": "json-file",
            "options": {"max-size": "1m", "max-file": "1"},
        },
    }
    return {
        "services": {
            "candidate-api": {
                **common,
                "image": api_image,
                "environment": environment,
                "volumes": [
                    mount_source(original_api, "/run/secrets/db_password")
                    + ":/run/secrets/db_password:ro",
                    str(ROOT / "config") + ":/config/analysis:ro",
                    mount_source(original_api, "/config/source-settings")
                    + ":/config/source-settings:ro",
                ],
                "tmpfs": ["/tmp:rw,noexec,nosuid,size=64m"],
                "mem_limit": "512m",
                "networks": {"database": {}, "ingress": {"aliases": ["api"]}},
            },
            "candidate-proxy": {
                **common,
                "image": proxy_image,
                "cap_add": ["NET_BIND_SERVICE"],
                "environment": {
                    "DOMAIN": "localhost",
                    "TLS_ISSUER": "internal",
                    "HTTPS_REDIRECT_PORT": str(port),
                },
                "volumes": [
                    mount_source(original_proxy, "/run/secrets/invited_users")
                    + ":/run/secrets/invited_users:ro"
                ],
                "tmpfs": [
                    "/data:rw,nosuid,size=16m",
                    "/config:rw,nosuid,size=16m",
                    "/var/log/caddy:rw,nosuid,size=16m",
                ],
                "ports": [f"127.0.0.1:{port}:443"],
                "networks": ["ingress"],
                "mem_limit": "256m",
            },
        },
        "networks": {
            "database": {"external": True, "name": database_networks[0]},
            "ingress": {},
        },
    }


DB_EVIDENCE = """
import hashlib,json
from pathlib import Path
from sqlalchemy import inspect,text
from app.core.database import create_configured_database_engine
engine=create_configured_database_engine().execution_options(postgresql_readonly=True)
with engine.connect() as c:
    c=c.execution_options(isolation_level="REPEATABLE READ")
    with c.begin():
        result={"role":c.scalar(text("SELECT current_user")),
                "read_only":c.scalar(text("SHOW transaction_read_only")),
                "can_write":c.scalar(text("SELECT has_table_privilege(current_user,'daily_prices','INSERT,UPDATE,DELETE,TRUNCATE')")),
                "revision":c.scalar(text("SELECT version_num FROM alembic_version"))}
        available=set(inspect(c).get_table_names())
        for table in ('stocks','daily_prices','technical_indicators','data_sync_jobs',
                      'research_snapshots','research_closes'):
            if table not in available: continue
            rows=c.execute(text(f"SELECT row_to_json(t)::text FROM {table} t ORDER BY 1")).scalars()
            digest=hashlib.sha256();count=0
            for row in rows:
                digest.update((row+'\\n').encode());count+=1
            result[table]={"count":count,"sha256":digest.hexdigest()}
        result['uncollected']=c.scalar(text("SELECT symbol FROM stocks s WHERE NOT EXISTS (SELECT 1 FROM daily_prices p WHERE p.symbol=s.symbol) ORDER BY symbol LIMIT 1"))
print(json.dumps(result))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-api", required=True)
    parser.add_argument("--candidate-proxy", required=True)
    parser.add_argument("--port", type=int, default=19443)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument(
        "--existing-analysis",
        action="store_true",
        help="The current rollback API already provides analysis and research",
    )
    parser.add_argument(
        "--research-symbol", help="Also verify an existing real research snapshot"
    )
    args = parser.parse_args()
    if args.research_symbol and (
        not args.existing_analysis
        or not re.fullmatch(r"[0-9]{6}\.(SH|SZ)", args.research_symbol)
    ):
        parser.error(
            "Research symbol requires --existing-analysis and a canonical stock code"
        )
    if not 19000 <= args.port <= 19999:
        raise ValueError("Rehearsal port must be in 19000..19999")
    os.umask(0o077)
    name = "stockinsight-analysis-check-" + uuid4().hex[:8]
    directory = ROOT / "data/releases" / name
    directory.mkdir(parents=True)
    file = directory / "compose.json"
    manifest = {
        "project": name,
        "scope": "isolated-loopback-rehearsal",
        "stages": [],
        "checks": [],
    }
    original_api, original_proxy = inspect(SOURCE_API), inspect(SOURCE_PROXY)
    originals = {
        value["Name"].lstrip("/"): identity(value)
        for value in json.loads(
            run("docker", "inspect", *run("docker", "ps", "-aq").split())
        )
    }
    manifest["original_containers"] = originals
    manifest["source_commit"] = run("git", "rev-parse", "HEAD").strip()
    manifest["frontend_source_files"] = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((ROOT / "frontend/src").rglob("*"))
        if path.is_file()
    }
    manifest["backend_source_files"] = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((ROOT / "backend/app").rglob("*.py"))
    }
    protected_files = [
        ROOT / ".env.production",
        *sorted((ROOT / "config").rglob("*.json")),
    ]
    protected_hashes = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in protected_files
    }
    manifest["protected_file_hashes"] = protected_hashes
    new_api = json.loads(run("docker", "image", "inspect", args.candidate_api))[0]["Id"]
    new_proxy = json.loads(run("docker", "image", "inspect", args.candidate_proxy))[0][
        "Id"
    ]
    manifest["candidate_images"] = {"APP_IMAGE": new_api, "PROXY_IMAGE": new_proxy}
    manifest["previous_images"] = {
        "APP_IMAGE": original_api["Image"],
        "PROXY_IMAGE": original_proxy["Image"],
    }
    password = (ROOT / "secrets/production/preview_password").read_text().strip()
    origin = f"https://localhost:{args.port}"
    ca = directory / "rehearsal-ca.crt"
    command = [
        "docker",
        "compose",
        "--env-file",
        "/dev/null",
        "-p",
        name,
        "-f",
        str(file),
    ]
    current = None
    active_stage = None

    def save():
        (directory / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False)
        )

    def expect(path, status=200, **kwargs):
        actual, body = request(origin, ca, password, path, **kwargs)
        manifest["checks"].append(
            {
                "stage": active_stage,
                "path": path.split("?")[0],
                "expected": status,
                "actual": actual,
            }
        )
        if actual != status:
            raise ValueError(f"Unexpected status for {path.split('?')[0]}: {actual}")
        return body

    def stage(label, api_image, proxy_image, new=False):
        nonlocal current, active_stage
        active_stage = label
        print("STAGE " + label, flush=True)
        file.write_text(
            json.dumps(
                compose_spec(
                    api_image, proxy_image, original_api, original_proxy, args.port
                )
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
                expect("/api/v1/health")
                break
            except (subprocess.CalledProcessError, OSError, ValueError):
                if time.monotonic() >= deadline:
                    raise TimeoutError("Rehearsal startup timeout") from None
                time.sleep(1)
        home = expect("/")
        expect("/", 401, authenticated=False)
        expect("/learn")
        expect("/docs", 404)
        expect("/openapi.json", 404)
        expect("/api/v1/system/source-policy", 403, method="POST")
        expect("/api/v1/stocks?page_size=1")
        expect(
            "/api/v1/stocks/600519.SH/prices?start_date=2026-01-01&end_date=2026-12-31"
        )
        expect(
            "/api/v1/stocks/600519.SH/analysis?start_date=2026-01-01&end_date=2026-12-31",
            200 if new or args.existing_analysis else 404,
        )
        if args.existing_analysis:
            research = json.loads(
                expect(
                    "/api/v1/stocks/600519.SH/research?start_date=2026-01-01&end_date=2026-10-19"
                )
            )
            assert research["status"] == "no_data" and research["statistics"] is None
            if args.research_symbol:
                symbol = args.research_symbol
                snapshot = json.loads(
                    expect(
                        f"/api/v1/stocks/{symbol}/research?start_date=2026-01-01&end_date=2026-10-19"
                    )
                )
                assert (
                    snapshot["status"] == "complete"
                    and snapshot["statistics"] is not None
                )
                pinned = json.loads(
                    expect(
                        f"/api/v1/stocks/{symbol}/research?start_date=2026-01-01&end_date=2026-10-19"
                        f"&version={snapshot['snapshot']['id']}"
                    )
                )
                assert snapshot == pinned
        result = {
            "stage": label,
            "api": api_image,
            "proxy": proxy_image,
            "home_sha256": hashlib.sha256(home).hexdigest(),
            "security_and_queries": "passed",
        }
        manifest["stages"].append(result)
        current = result
        save()
        return result

    try:
        # Do not change dependencies silently when deriving an image from an existing runtime.
        dependency_hashes = json.loads(
            run(
                "docker",
                "exec",
                SOURCE_API,
                "python",
                "-c",
                "import hashlib,json;from pathlib import Path;print(json.dumps({n:hashlib.sha256(Path(n).read_bytes()).hexdigest() for n in ['pyproject.toml','constraints.txt']}))",
            )
        )
        assert dependency_hashes == {
            n: hashlib.sha256((ROOT / "backend" / n).read_bytes()).hexdigest()
            for n in dependency_hashes
        }
        manifest["dependency_files_match_previous_runtime"] = True
        previous = stage(
            "previous_pair", original_api["Image"], original_proxy["Image"]
        )
        db_before = json.loads(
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
        assert (
            db_before["role"] == "si_api"
            and db_before["read_only"] == "on"
            and not db_before["can_write"]
        )
        stage("new_api_old_frontend", new_api, original_proxy["Image"], True)
        built_sources = json.loads(
            run(
                *command,
                "exec",
                "-T",
                "candidate-api",
                "python",
                "-c",
                "import hashlib,json;from pathlib import Path;"
                "print(json.dumps({'backend/'+str(p):hashlib.sha256(p.read_bytes()).hexdigest() "
                "for p in Path('app').rglob('*.py')}))",
            )
        )
        assert built_sources == manifest["backend_source_files"]
        manifest["candidate_api_source_matches"] = True
        paired = stage("candidate_pair", new_api, new_proxy, True)
        assert paired["home_sha256"] != previous["home_sha256"]
        assert (
            paired["home_sha256"]
            == hashlib.sha256(
                (ROOT / "frontend/dist/index.html").read_bytes()
            ).hexdigest()
        )
        today = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
        symbols = ["000001.SZ", "600519.SH", "300750.SZ", "600036.SH", "000016.SZ"]
        if db_before["uncollected"]:
            symbols.append(db_before["uncollected"])
        coverage = json.loads(
            expect("/api/v1/stocks/coverage?symbols=" + ",".join(symbols))
        )
        manifest["coverage"] = coverage
        manifest["real_analysis"] = []
        for symbol in symbols:
            data = json.loads(
                expect(
                    f"/api/v1/stocks/{symbol}/analysis?start_date=2026-01-01&end_date={today}&limit=1000"
                )
            )
            assert not data["prices"]["has_more"] and not data["indicators"]["has_more"]
            if data["health"]["status"] != "complete":
                assert not data["observations"]
            closes = [Decimal(row["close"]) for row in data["prices"]["items"]]
            last = (
                data["indicators"]["items"][-1] if data["indicators"]["items"] else None
            )
            if last and len(closes) >= 60:
                with localcontext() as context:
                    context.prec = 40
                    for window in (5, 20, 60):
                        value = (sum(closes[-window:]) / window).quantize(
                            Decimal("0.0001"), rounding=ROUND_HALF_UP
                        )
                        assert value == Decimal(last[f"ma{window}"])
            manifest["real_analysis"].append(
                {
                    "symbol": symbol,
                    "health": data["health"],
                    "observation_count": len(data["observations"]),
                    "data_revision": data["data_revision"],
                    "independent_latest_ma_check": "passed"
                    if last and len(closes) >= 60
                    else "insufficient_history",
                }
            )
        manifest["database_before"] = db_before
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
                *(["--research", "true"] if args.existing_analysis else []),
                *(
                    ["--research-symbol", args.research_symbol]
                    if args.research_symbol
                    else []
                ),
            )
            manifest["real_browser"] = "passed"
        stage("rollback_frontend_first", new_api, original_proxy["Image"], True)
        restored = stage(
            "rollback_previous_pair", original_api["Image"], original_proxy["Image"]
        )
        assert restored["home_sha256"] == previous["home_sha256"]
        db_after = json.loads(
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
        manifest["database_after"] = db_after
        manifest["database_unchanged"] = db_before == db_after
        assert manifest["database_unchanged"]
        manifest["status"] = "passed"
    except Exception as error:
        manifest["status"] = "failed"
        manifest["error_type"] = type(error).__name__
        raise
    finally:
        if file.exists():
            try:
                run(*command, "down", "--timeout", "10")
                manifest["temporary_stack_removed"] = True
            except subprocess.CalledProcessError:
                manifest["temporary_stack_removed"] = False
        manifest["original_services_unchanged"] = all(
            identity(inspect(name)) == record for name, record in originals.items()
        )
        manifest["protected_files_unchanged"] = protected_hashes == {
            str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in protected_files
        }
        if not all(
            manifest.get(key)
            for key in (
                "original_services_unchanged",
                "temporary_stack_removed",
                "protected_files_unchanged",
            )
        ):
            manifest["status"] = "failed"
        save()
        print("EVIDENCE " + str(directory / "manifest.json"), flush=True)
    assert (
        manifest["original_services_unchanged"]
        and manifest["temporary_stack_removed"]
        and manifest["protected_files_unchanged"]
    )
    print(
        "PASS paired release, real data, reverse-order rollback; original services unchanged",
        flush=True,
    )


if __name__ == "__main__":
    main()
