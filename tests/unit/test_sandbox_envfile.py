"""Pure checks for the mock-sandbox .env writer."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_path = Path(__file__).resolve().parents[2] / "scripts" / "sandbox" / "envfile.py"
_spec = importlib.util.spec_from_file_location("sandbox_envfile", _path)
assert _spec is not None and _spec.loader is not None
envfile = importlib.util.module_from_spec(_spec)
sys.modules["sandbox_envfile"] = envfile
_spec.loader.exec_module(envfile)


class TestBuildEnv:
    def test_drops_real_deployment_settings_and_keeps_secrets(self):
        existing = "\n".join(
            [
                "GAM_OAUTH_CLIENT_ID=real-client",
                "GAM_OAUTH_CLIENT_SECRET=real-secret",
                "FLY_APP_NAME=my-app",
                "FLASK_SECRET_KEY='already-set'",
                "KEEP_ME=yes",
                "",
            ]
        )
        text, dropped = envfile.build_env(existing, port=8000, postgres_port=5432)
        assert dropped == ["FLY_APP_NAME", "GAM_OAUTH_CLIENT_ID", "GAM_OAUTH_CLIENT_SECRET"]
        parsed = envfile.parse_assignments(text)
        assert "GAM_OAUTH_CLIENT_ID" not in parsed
        assert "GAM_OAUTH_CLIENT_SECRET" not in parsed
        assert "FLY_APP_NAME" not in parsed
        assert parsed["FLASK_SECRET_KEY"] == "already-set"
        assert parsed["KEEP_ME"] == "yes"
        assert parsed["ADCP_TESTING"] == "true"
        assert parsed["CREATE_DEMO_TENANT"] == "false"
        assert parsed["ENVIRONMENT"] == "development"
        assert parsed["ADCP_SALES_PORT"] == "8000"
        assert parsed["DATABASE_URL"] == (
            "postgresql://adcp_user:secure_password_change_me@127.0.0.1:5432/adcp?sslmode=disable"
        )
        assert parsed["ENCRYPTION_KEY"]
        assert parsed["ADCP_SIGNING_DEV_KEK"]

        rewritten, dropped_again = envfile.build_env(text, port=8000, postgres_port=5432)
        assert dropped_again == []
        assert envfile.parse_assignments(rewritten)["ENCRYPTION_KEY"] == parsed["ENCRYPTION_KEY"]
        assert envfile.parse_assignments(rewritten)["FLASK_SECRET_KEY"] == "already-set"

    def test_has_no_adapter_setting(self):
        text, _dropped = envfile.build_env("", port=9000, postgres_port=5433)
        keys = set(envfile.parse_assignments(text))
        assert "ADAPTER" not in keys
        assert not any("GAM" in key or "KEVEL" in key or "TRITON" in key for key in keys)
        assert envfile.parse_assignments(text)["ADCP_SALES_PORT"] == "9000"
