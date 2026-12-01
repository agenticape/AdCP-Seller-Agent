"""Print the sandbox URLs and the demo credential. No generated secrets."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.sandbox.envfile import DEMO_ACCOUNT_ID, DEMO_TOKEN, TENANT_ID
from src.core.config import get_settings


def render(port: int) -> str:
    base = f"http://localhost:{port}"
    return "\n".join(
        [
            "",
            "Mock sandbox is up. Adapter: mock.",
            "",
            f"  MCP      {base}/mcp",
            f"  A2A      {base}/a2a",
            f"  Card     {base}/.well-known/agent-card.json",
            f"  Admin    {base}/admin",
            f"  Health   {base}/health",
            "",
            f"  Authorization: Bearer {DEMO_TOKEN}",
            f"  Tenant id: {TENANT_ID}",
            f"  Sandbox account id: {DEMO_ACCOUNT_ID}",
            "",
            "Use localhost in the URL. A request to 127.0.0.1 does not match this",
            f"tenant's host; send header x-adcp-tenant: {TENANT_ID} on that host.",
            "",
            "The Admin UI has no password. The sandbox OIDC issuer (sandbox.example)",
            "does not resolve, so the UI does not complete a sign-in. Call the API",
            "with the bearer token above.",
            "",
            "Compliance check:",
            "  npx @adcp/sdk@latest storyboard run "
            f"{base}/mcp media_buy_seller --json --allow-http --auth {DEMO_TOKEN}",
            "",
            "Logs: .sandbox/server.log (Windows also writes .sandbox/server.err)",
            "Stop: ./scripts/sandbox/down.sh   (Windows: .\\scripts\\sandbox\\down.ps1)",
            "",
        ]
    )


def main() -> None:
    print(render(get_settings().runtime.adcp_sales_port))


if __name__ == "__main__":
    main()
