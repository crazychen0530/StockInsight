"""Prevent release rehearsal from inheriting write credentials or public bindings."""

from copy import deepcopy

import pytest

from scripts.rehearse_analysis_release import compose_spec, mount_source


def source_api():
    return {
        "Config": {
            "Env": [
                "APP_ENV=production",
                "PGUSER=si_api",
                "PGHOST=db",
                "PGDATABASE=stockinsight",
                "PGPASSWORD_FILE=/run/secrets/db_password",
                "PGPASSWORD=fixture_must_not_be_copied",
                "SOURCE_POLICY_DIRECTORY=/config/source-settings",
            ]
        },
        "Mounts": [
            {
                "Source": "/fixture/api_password",
                "Destination": "/run/secrets/db_password",
                "RW": False,
            },
            {
                "Source": "/fixture/source-settings",
                "Destination": "/config/source-settings",
                "RW": False,
            },
        ],
        "NetworkSettings": {
            "Networks": {"production_database": {}, "production_ingress": {}}
        },
    }


def source_proxy():
    return {
        "Mounts": [
            {
                "Source": "/fixture/invited_users",
                "Destination": "/run/secrets/invited_users",
                "RW": False,
            }
        ]
    }


def test_rehearsal_only_uses_loopback_private_network_and_read_only_secrets():
    spec = compose_spec(
        "sha256:newapp", "sha256:newproxy", source_api(), source_proxy(), 19443
    )
    api = spec["services"]["candidate-api"]
    proxy = spec["services"]["candidate-proxy"]
    assert proxy["ports"] == ["127.0.0.1:19443:443"]
    assert api["read_only"] and proxy["read_only"]
    assert "ports" not in api and "database" not in proxy["networks"]
    assert "PGPASSWORD" not in api["environment"]
    assert all(value.endswith(":ro") for value in api["volumes"] + proxy["volumes"])
    assert proxy["tmpfs"] and not any(
        "caddy_data" in value for value in proxy["volumes"]
    )
    assert spec["networks"]["ingress"] == {}
    assert spec["networks"]["database"] == {
        "external": True,
        "name": "production_database",
    }


@pytest.mark.parametrize("value", ["si_owner", "si_worker", "postgres"])
def test_rehearsal_rejects_non_readonly_role(value):
    api = source_api()
    api["Config"]["Env"][1] = "PGUSER=" + value
    with pytest.raises(ValueError, match="read-only API role"):
        compose_spec("app", "proxy", api, source_proxy(), 19443)


def test_mount_must_be_exactly_one_readonly_entry():
    api = source_api()
    writable = deepcopy(api)
    writable["Mounts"][0]["RW"] = True
    for source in (writable, {"Mounts": []}, {"Mounts": api["Mounts"] * 2}):
        with pytest.raises(ValueError):
            mount_source(source, "/run/secrets/db_password")


@pytest.mark.parametrize("port", [18443, 18999, 20000, "19443", True])
def test_rehearsal_refuses_existing_entrypoint_and_outside_dedicated_ports(port):
    with pytest.raises(ValueError, match="Rehearsal port"):
        compose_spec("app", "proxy", source_api(), source_proxy(), port)
