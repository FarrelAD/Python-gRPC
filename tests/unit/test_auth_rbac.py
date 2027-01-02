"""Unit tests for scrypt hashing, HS256 JWT, RBAC site enforcement, and Place 2 -> Place 1 sync."""

from __future__ import annotations

from fastapi.testclient import TestClient

from oyivolt_mbem.apps.central_service.app import create_app as create_central_app
from oyivolt_mbem.apps.central_service.config import CentralSettings
from oyivolt_mbem.apps.site_service.app import create_app as create_site_app
from oyivolt_mbem.apps.site_service.config import SiteSettings
from oyivolt_mbem.core.common.auth import (
    AuthenticatedUser,
    UserRecord,
    can_access_site,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_scrypt_hash_and_verify() -> None:
    hashed = hash_password("s3cr3t-pass!")
    assert hashed.startswith("scrypt$")
    assert verify_password("s3cr3t-pass!", hashed)
    assert not verify_password("wrong-pass", hashed)


def test_jwt_roundtrip_and_tamper_rejection() -> None:
    user = AuthenticatedUser(username="op1", role="operator", allowed_buildings=["*"])
    token = create_access_token(
        user, "super-secret-key-for-unit-tests-01", expires_in_s=60
    )
    decoded = decode_access_token(token, "super-secret-key-for-unit-tests-01")
    assert decoded is not None
    assert decoded.username == "op1"
    assert decoded.role == "operator"

    assert decode_access_token(token, "wrong-secret-key-for-unit-tests-01") is None
    tampered = token[:-4] + "AAAA"
    assert decode_access_token(tampered, "super-secret-key-for-unit-tests-01") is None


def test_rbac_site_matrix() -> None:
    admin = AuthenticatedUser(username="a", role="admin", allowed_buildings=["*"])
    company_mgr = AuthenticatedUser(
        username="cm", role="company_manager", allowed_buildings=["*"]
    )
    operator = AuthenticatedUser(
        username="op", role="operator", allowed_buildings=["*"]
    )
    bldg_mgr = AuthenticatedUser(
        username="bm", role="building_manager", allowed_buildings=["BLDG-01"]
    )

    # Place 2 (Central): only admin & company_manager allowed
    assert can_access_site(admin, site="central")
    assert can_access_site(company_mgr, site="central")
    assert not can_access_site(operator, site="central")
    assert not can_access_site(bldg_mgr, site="central")

    # Place 1 (On-Site): operator can visit any; building_manager only assigned building
    assert can_access_site(operator, site="site", building_id="BLDG-01")
    assert can_access_site(operator, site="site", building_id="BLDG-02")
    assert can_access_site(bldg_mgr, site="site", building_id="BLDG-01")
    assert not can_access_site(bldg_mgr, site="site", building_id="BLDG-02")


def test_external_auth_admin_and_internal_sync() -> None:
    cfg = CentralSettings(
        grpc_port=0,
        auth_jwt_secret="test-jwt-secret-key-for-unit-tests",
        auth_admin_username="admin",
        auth_admin_password="admin-password",
        grpc_auth_token="sync-secret",
    )
    app = create_central_app(cfg)
    with TestClient(app) as client:
        # Public status
        status_res = client.get("/api/auth/status")
        assert status_res.status_code == 200
        assert status_res.json()["auth_required"] is True

        # Protected endpoint requires token
        assert client.get("/api/buildings").status_code == 401

        # Admin login
        login_res = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "admin-password"},
        )
        assert login_res.status_code == 200
        admin_token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {admin_token}"}

        # Create operator, building_manager, company_manager
        assert (
            client.post(
                "/api/admin/users",
                headers=headers,
                json={
                    "username": "tech1",
                    "password": "tech-password",
                    "role": "operator",
                    "allowed_buildings": ["*"],
                },
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/admin/users",
                headers=headers,
                json={
                    "username": "mgr_bldg1",
                    "password": "mgr-password",
                    "role": "building_manager",
                    "allowed_buildings": ["BLDG-01"],
                },
            ).status_code
            == 201
        )

        # Operator & building_manager are blocked from logging into Place 2
        op_login = client.post(
            "/api/auth/login",
            json={"username": "tech1", "password": "tech-password"},
        )
        assert op_login.status_code == 403

        bm_login = client.post(
            "/api/auth/login",
            json={"username": "mgr_bldg1", "password": "mgr-password"},
        )
        assert bm_login.status_code == 403

        # Internal sync endpoint requires sync token and filters by building_id
        assert (
            client.get("/api/internal/users-sync?building_id=BLDG-01").status_code
            == 401
        )
        sync_b1 = client.get(
            "/api/internal/users-sync?building_id=BLDG-01",
            headers={"Authorization": "Bearer sync-secret"},
        )
        assert sync_b1.status_code == 200
        names_b1 = {u["username"] for u in sync_b1.json()}
        assert names_b1 == {"admin", "tech1", "mgr_bldg1"}

        sync_b2 = client.get(
            "/api/internal/users-sync?building_id=BLDG-02",
            headers={"Authorization": "Bearer sync-secret"},
        )
        assert sync_b2.status_code == 200
        names_b2 = {u["username"] for u in sync_b2.json()}
        assert names_b2 == {"admin", "tech1"}


def test_onsite_login_with_synced_users() -> None:
    cfg = SiteSettings(
        building_id="BLDG-01",
        auth_jwt_secret="test-jwt-secret-key-for-unit-tests",
    )
    app = create_site_app(cfg)
    with TestClient(app) as client:
        # Simulate synced users from Place 2
        import asyncio

        asyncio.run(
            app.state.user_store.sync_users(
                [
                    UserRecord(
                        username="tech1",
                        password_hash=hash_password("tech-password"),
                        role="operator",
                        allowed_buildings=["*"],
                    ),
                    UserRecord(
                        username="mgr_bldg2",
                        password_hash=hash_password("mgr-password"),
                        role="building_manager",
                        allowed_buildings=["BLDG-02"],
                    ),
                ]
            )
        )

        # Operator can log in on BLDG-01
        op_res = client.post(
            "/api/auth/login",
            json={"username": "tech1", "password": "tech-password"},
        )
        assert op_res.status_code == 200
        token = op_res.json()["access_token"]
        assert (
            client.get(
                "/api/devices", headers={"Authorization": f"Bearer {token}"}
            ).status_code
            == 200
        )

        # BLDG-02 manager is rejected on BLDG-01
        bm_res = client.post(
            "/api/auth/login",
            json={"username": "mgr_bldg2", "password": "mgr-password"},
        )
        assert bm_res.status_code == 403

        # Password change is rejected on Place 1
        chg_p1 = client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "current_password": "tech-password",
                "new_password": "new-tech-password",
            },
        )
        assert chg_p1.status_code == 403


def test_change_own_password_place2() -> None:
    cfg = CentralSettings(
        auth_jwt_secret="test-jwt-secret-key-for-unit-tests",
        auth_admin_password="admin-password",
    )
    app = create_central_app(cfg)
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "admin-password"},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]

        wrong = client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "current_password": "wrong-password",
                "new_password": "new-admin-password",
            },
        )
        assert wrong.status_code == 401

        ok = client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "current_password": "admin-password",
                "new_password": "new-admin-password",
            },
        )
        assert ok.status_code == 200
        assert ok.json() == {"updated": True}

        assert (
            client.post(
                "/api/auth/login",
                json={"username": "admin", "password": "admin-password"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/login",
                json={"username": "admin", "password": "new-admin-password"},
            ).status_code
            == 200
        )


def test_derive_central_http_url_handles_explicit_local_and_tls() -> None:
    from oyivolt_mbem.apps.site_service.sync.user_sync import derive_central_http_url

    assert (
        derive_central_http_url(
            "https://cloud.example.com/", "grpc.example.com:443", tls_enabled=True
        )
        == "https://cloud.example.com"
    )
    assert (
        derive_central_http_url(
            None, "external.cloud.internal:50051", tls_enabled=False
        )
        == "http://external.cloud.internal:8080"
    )
    assert (
        derive_central_http_url(None, "grpc.example.com:443", tls_enabled=True) is None
    )
    assert derive_central_http_url(None, None) is None


async def test_onsite_user_sync_uses_async_httpx() -> None:
    import httpx

    from oyivolt_mbem.apps.site_service.sync.user_sync import sync_site_users
    from oyivolt_mbem.core.common.auth import hash_password
    from oyivolt_mbem.core.common.user_store import InMemoryUserStore

    captured_auth: list[str | None] = []
    captured_query: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_auth.append(request.headers.get("authorization"))
        captured_query.append(str(request.url))
        return httpx.Response(
            200,
            json=[
                {
                    "username": "op1",
                    "password_hash": hash_password("secret123"),
                    "role": "operator",
                    "allowed_buildings": ["BLDG-01"],
                    "is_active": True,
                }
            ],
        )

    store = InMemoryUserStore()
    synced = await sync_site_users(
        central_http_url="https://central.example.com",
        building_id="BLDG-01",
        user_store=store,
        auth_token="sync-token",
        transport=httpx.MockTransport(_handler),
    )
    assert synced == 1
    assert captured_auth == ["Bearer sync-token"]
    assert captured_query == [
        "https://central.example.com/api/internal/users-sync?building_id=BLDG-01"
    ]
    user = await store.get_user("op1")
    assert user is not None
    assert user.role == "operator"
