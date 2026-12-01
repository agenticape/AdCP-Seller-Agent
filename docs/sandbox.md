# Local mock sandbox

One command runs this sales agent on your machine against the mock adapter and a fictional demo catalogue. It does not connect to a real ad server, an SSP, or production data.

## Prerequisites

- Docker, with the daemon running. Docker Desktop is the usual install on Windows and macOS.
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- Node.js, only for the AdCP compliance check below

## Start

From the repository root:

```bash
./scripts/sandbox/up.sh
```

On Windows, in PowerShell:

```powershell
.\scripts\sandbox\up.ps1
```

The command:

1. Writes secrets into `.env` (git ignores that file). Existing `ENCRYPTION_KEY`, `FLASK_SECRET_KEY`, and signing passphrase values are kept. Settings that name a real domain, a Fly app, or Google Ad Manager credentials are removed from `.env`.
2. Starts the Postgres service from `docker-compose.yml`, with `docker-compose.sandbox.yml` publishing it on `127.0.0.1` only.
3. Runs migrations.
4. Seeds the `default` tenant: mock adapter, fictional publisher `demo.example`, two fictional products, a bearer token, and a sandbox account.
5. Starts the server and prints the URLs.

Override the listen port with `SANDBOX_PORT` (default `8000`) and the Postgres host port with `SANDBOX_POSTGRES_PORT` (default `5432`).

There is no adapter switch. `SANDBOX_ADAPTER` must be unset or `mock`. Every start sets the demo tenant's adapter to `mock` and clears ad-server credentials stored on that tenant.

### What the banner prints

| | |
|---|---|
| MCP | `http://localhost:8000/mcp` |
| A2A | `http://localhost:8000/a2a` |
| Agent card | `http://localhost:8000/.well-known/agent-card.json` |
| Admin UI | `http://localhost:8000/admin` |
| Bearer token | `sandbox-demo-token` |
| Tenant id | `default` |
| Account id | `sandbox-demo-account` |

Call the API with `Authorization: Bearer sandbox-demo-token`.

The Admin UI has no password. The sandbox stores an OIDC client whose issuer is `https://sandbox.example`, which does not resolve, so the UI does not complete a sign-in. The bearer token is the demo credential.

Stop the server and Postgres with `./scripts/sandbox/down.sh` (Windows: `.\scripts\sandbox\down.ps1`). The database volume is kept. Server logs are in `.sandbox/server.log`.

## Compliance check

With the sandbox listening:

```bash
npx @adcp/sdk@latest storyboard run http://localhost:8000/mcp media_buy_seller --json --allow-http --auth sandbox-demo-token
```

`--allow-http` is required because the origin is plain HTTP. Use `localhost` in the URL. If you changed `SANDBOX_PORT`, use that port.

`--auth sandbox-demo-token` presents the demo principal. Without it, the `@adcp/sdk` storyboard runner signs the discovery call, this seller rejects that credential with HTTP 401, and every step fails before it is graded.

## Tests

```bash
make quality          # format, lint, typecheck, and unit tests
tox -e integration    # integration tests against PostgreSQL
./run_all_tests.sh    # the full suite
```

`scripts/run-test.sh tests/integration/test_foo.py -x` runs one integration test and starts the test database.

## Local behavior the scripts work around

These are properties of the current server. The sandbox scripts avoid them. They do not change the server.

- **Migrations insert a bare tenant.** `scripts/ops/migrate.py` creates a `default` tenant with no principal and no products, so a later `CREATE_DEMO_TENANT` seed finds the row and skips it. `scripts/setup/init_database.py` also still constructs `Product` with `is_fixed_price` and `cpm`, columns the table no longer has. The sandbox leaves `CREATE_DEMO_TENANT` unset (false) and seeds through `scripts/setup/seed_products.py` after migrate.
- **`localhost` and `127.0.0.1` are different hosts.** The demo tenant's `virtual_host` is `localhost:<port>`. A client that uses `127.0.0.1` does not select that tenant. Send `x-adcp-tenant: default` on those requests, or use `localhost`.
- **The mock adapter does not satisfy the setup checklist on its own.** `create_media_buy` refuses until critical setup tasks are complete, and the checklist treats the mock adapter as unconfigured unless `ADCP_TESTING=true`. The sandbox sets that flag and seeds the other critical rows (currency, publisher, products, principal, and an OIDC-enabled row with setup mode off). The flag also turns on the other testing allowances: debug routes, loopback webhooks, relaxed brand checks, and the checked-in creative formats. It does not select a real adapter.
- **An IPv4-only bind misses Node's `localhost`.** Node dials `::1` first. The sandbox server listens on `::` with IPv6-only mode off, so both `::1` and `127.0.0.1` reach MCP and A2A. `scripts/run_server.py` binds `0.0.0.0` by default, which does not.
