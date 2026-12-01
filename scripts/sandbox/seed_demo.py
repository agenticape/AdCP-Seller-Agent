"""Seed the local mock sandbox tenant.

Migrations insert a bare ``default`` tenant (``scripts/ops/migrate.py`` calls
``ensure_default_tenant_exists``) before the stock demo seed can run, and
``scripts/setup/init_database.py`` still passes ``is_fixed_price`` and ``cpm``
into ``Product``. This script runs after migrate and fills that tenant through
``seed_product``, which writes the current pricing rows.

There is no adapter argument. The tenant is the mock adapter, and stored
ad-server credentials on that row are cleared.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import select

from scripts.sandbox.envfile import DEMO_ACCOUNT_ID, DEMO_PRINCIPAL_ID, DEMO_TOKEN, PUBLISHER_DOMAIN, TENANT_ID
from scripts.setup.seed_products import canonical_declaration, seed_product, seed_verified_website
from src.core.config import get_settings
from src.core.credentials import hash_token
from src.core.database.database_session import get_db_session
from src.core.database.models import (
    Account,
    AdapterConfig,
    AgentAccountAccess,
    CurrencyLimit,
    PropertyTag,
    Tenant,
    TenantAuthConfig,
)
from src.core.database.repositories.principal import PrincipalRepository
from src.core.database.repositories.principal_lookup import find_principal_by_token_hash
from src.services.setup_checklist_service import validate_setup_complete

MOCK_ADAPTER = "mock"


def demo_products() -> list[dict]:
    """Fictional products. Nothing here names a real publisher's inventory."""
    return [
        {
            "product_id": "demo_display_ros",
            "name": "Demo Display, Run of Site",
            "description": "Fictional run-of-site display inventory for the local mock sandbox.",
            "format_options": [canonical_declaration("image", "display_300x250_image", width=300, height=250)],
            "targeting_template": {"geo_countries": ["US"]},
            "delivery_type": "guaranteed",
            "pricing": {"model": "cpm", "rate": 8.5, "currency": "USD", "is_fixed": True},
        },
        {
            "product_id": "demo_video_preroll",
            "name": "Demo Video, Pre-roll",
            "description": "Fictional pre-roll video inventory for the local mock sandbox.",
            "format_options": [canonical_declaration("video_hosted", "video_standard_30s", duration_ms_exact=30000)],
            "targeting_template": {"content_cat_any_of": ["sports"]},
            "delivery_type": "guaranteed",
            "pricing": {"model": "cpm", "rate": 18.0, "currency": "USD", "is_fixed": True},
        },
    ]


def _force_mock_adapter(session, tenant_id: str) -> None:
    """Make *tenant_id* a mock tenant and drop stored ad-server credentials."""
    config = session.get(AdapterConfig, tenant_id)
    if config is None:
        config = AdapterConfig(tenant_id=tenant_id, adapter_type=MOCK_ADAPTER)
        session.add(config)
    config.adapter_type = MOCK_ADAPTER
    config.gam_network_code = None
    config.gam_service_account_json = None
    config.gam_refresh_token = None
    config.gam_service_account_email = None
    config.kevel_network_id = None
    config.kevel_api_key = None
    config.triton_station_id = None
    config.triton_api_key = None
    config.config_json = {}
    if config.adapter_type != MOCK_ADAPTER:
        raise RuntimeError("sandbox seed refused to leave a non-mock adapter in place")


def _apply_tenant(session, port: int) -> Tenant:
    virtual_host = f"localhost:{port}"
    tenant = session.scalars(select(Tenant).filter_by(tenant_id=TENANT_ID)).first()
    now = datetime.now(UTC)
    if tenant is None:
        tenant = Tenant(
            tenant_id=TENANT_ID,
            name="Sandbox Demo Publisher",
            subdomain="default",
            virtual_host=virtual_host,
            is_active=True,
            billing_plan="standard",
            created_at=now,
            updated_at=now,
        )
        session.add(tenant)
        session.flush()
    tenant.name = "Sandbox Demo Publisher"
    tenant.virtual_host = virtual_host
    tenant.ad_server = MOCK_ADAPTER
    tenant.is_active = True
    tenant.auth_setup_mode = False
    tenant.account_sandbox = True
    tenant.brand_manifest_policy = "public"
    tenant.human_review_required = False
    tenant.authorized_emails = ["sandbox@example.com"]
    tenant.updated_at = now
    return tenant


def _ensure_auth(session, tenant_id: str) -> None:
    auth = session.scalars(select(TenantAuthConfig).filter_by(tenant_id=tenant_id)).first()
    if auth is None:
        auth = TenantAuthConfig(tenant_id=tenant_id)
        session.add(auth)
    # A stored flag, not a live identity provider. The issuer does not resolve.
    auth.oidc_enabled = True
    auth.oidc_provider = "custom"
    auth.oidc_discovery_url = "https://sandbox.example/.well-known/openid-configuration"
    auth.oidc_client_id = "sandbox-demo-client"


def _ensure_currency_and_tag(session, tenant_id: str) -> None:
    if session.scalars(select(CurrencyLimit).filter_by(tenant_id=tenant_id, currency_code="USD")).first() is None:
        session.add(
            CurrencyLimit(
                tenant_id=tenant_id,
                currency_code="USD",
                min_package_budget=Decimal("0"),
                max_daily_package_spend=Decimal("100000"),
            )
        )
    if session.scalars(select(PropertyTag).filter_by(tenant_id=tenant_id, tag_id="all_inventory")).first() is None:
        session.add(
            PropertyTag(
                tag_id="all_inventory",
                tenant_id=tenant_id,
                name="All Inventory",
                description="Fictional tag covering the sandbox publisher.",
            )
        )


def _ensure_principal(session, tenant_id: str) -> str:
    existing = find_principal_by_token_hash(session, hash_token(DEMO_TOKEN))
    if existing is None:
        PrincipalRepository(session, tenant_id).create_with_token(
            DEMO_TOKEN,
            principal_id=DEMO_PRINCIPAL_ID,
            name="Sandbox Demo Advertiser",
            platform_mappings={"mock": {"advertiser_id": "sandbox-demo-advertiser"}},
        )
        return DEMO_PRINCIPAL_ID
    if existing.tenant_id != tenant_id:
        existing.tenant_id = tenant_id
    return existing.principal_id


def _ensure_account(session, tenant_id: str, principal_id: str) -> None:
    from adcp.types import BrandReference

    account = session.scalars(select(Account).filter_by(tenant_id=tenant_id, account_id=DEMO_ACCOUNT_ID)).first()
    if account is None:
        account = Account(
            tenant_id=tenant_id,
            account_id=DEMO_ACCOUNT_ID,
            name="Sandbox Demo Account",
            status="active",
            operator=PUBLISHER_DOMAIN,
            brand=BrandReference(domain=PUBLISHER_DOMAIN),
            principal_id=principal_id,
        )
        session.add(account)
        session.flush()
    account.sandbox = True
    account.status = "active"
    grant = session.scalars(
        select(AgentAccountAccess).filter_by(tenant_id=tenant_id, principal_id=principal_id, account_id=DEMO_ACCOUNT_ID)
    ).first()
    if grant is None:
        session.add(AgentAccountAccess(tenant_id=tenant_id, principal_id=principal_id, account_id=DEMO_ACCOUNT_ID))


def _hold_publisher(session, tenant_id: str) -> None:
    """Store demo.example's adagents.json for the tenant's current agent URL.

    ``seed_verified_website`` does not rewrite a publisher it already stored, so a
    second run after the listen port changes would leave an authorization for the
    old origin. Re-applying the document keeps the stored file on the URL the
    server publishes now.
    """
    if seed_verified_website(session, tenant_id, PUBLISHER_DOMAIN, name="Demo Example"):
        return
    from src.core.database.repositories.publisher import PublisherRepository
    from src.core.database.repositories.tenant_config import TenantConfigRepository
    from src.services.publisher_ingest import apply_document, website_document, website_property_id

    session.flush()
    tenant = TenantConfigRepository(session, tenant_id).get_tenant()
    publishers = PublisherRepository(session, tenant_id)
    publisher = publishers.get(PUBLISHER_DOMAIN)
    if tenant is None or publisher is None:
        raise RuntimeError(f"sandbox publisher {PUBLISHER_DOMAIN} was not stored")
    document = website_document(
        tenant.agent_url,
        domain=PUBLISHER_DOMAIN,
        property_id=website_property_id(PUBLISHER_DOMAIN),
        name="Demo Example",
    )
    apply_document(publishers, publisher, document, agent_url=tenant.agent_url, fetched_at=datetime.now(UTC))


def seed() -> None:
    """Fill the demo tenant. Raises if the setup checklist is still incomplete."""
    port = get_settings().runtime.adcp_sales_port
    with get_db_session() as session:
        tenant = _apply_tenant(session, port)
        _force_mock_adapter(session, tenant.tenant_id)
        _ensure_auth(session, tenant.tenant_id)
        _ensure_currency_and_tag(session, tenant.tenant_id)
        session.flush()
        _hold_publisher(session, tenant.tenant_id)
        for spec in demo_products():
            seed_product(session, tenant.tenant_id, spec)
        principal_id = _ensure_principal(session, tenant.tenant_id)
        session.flush()
        _ensure_account(session, tenant.tenant_id, principal_id)
        session.commit()
    validate_setup_complete(TENANT_ID, sandbox=False)
    print(f"Seeded mock tenant {TENANT_ID} at localhost:{port}")


if __name__ == "__main__":
    seed()
