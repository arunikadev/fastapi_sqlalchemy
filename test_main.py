"""
Test Cases untuk FastAPI Microservice
======================================
- CRUD Operasional      : 6 test
- Alur Autentikasi      : 4 test
- Pengujian RBAC        : 4 test
--------------------------------------
Total                   : 14 test
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from main import app, Base, get_db

# ---------------------------------------------------------------------------
# Test database setup (in-memory SQLite, terisolasi dari DB produksi)
# ---------------------------------------------------------------------------
SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///./test.db"
engine_test = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=engine_test
)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_database():
    """Buat ulang semua tabel sebelum setiap test, hapus setelahnya."""
    Base.metadata.create_all(bind=engine_test)
    yield
    Base.metadata.drop_all(bind=engine_test)


client = TestClient(app)

# ---------------------------------------------------------------------------
# Helper: register & login untuk mendapatkan token
# ---------------------------------------------------------------------------

def _register_user(username: str, password: str, role: str = "user"):
    """Helper untuk register user."""
    return client.post(
        "/register",
        json={"username": username, "password": password, "role": role},
    )


def _login_user(username: str, password: str):
    """Helper untuk login dan mendapatkan token."""
    return client.post(
        "/login",
        data={"username": username, "password": password},
    )


def _get_admin_token():
    """Register admin & return Authorization header."""
    _register_user("admin1", "adminpass", role="admin")
    resp = _login_user("admin1", "adminpass")
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _get_user_token():
    """Register user biasa & return Authorization header."""
    _register_user("user1", "userpass", role="user")
    resp = _login_user("user1", "userpass")
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ===========================================================================
# A. CRUD OPERASIONAL (6 test)
# ===========================================================================


class TestCRUD:
    """Test suite untuk endpoint CRUD Items."""

    def test_create_item(self):
        """Test POST /items/ — admin dapat membuat item baru."""
        headers = _get_admin_token()
        response = client.post(
            "/items/",
            json={"name": "Laptop", "description": "Gaming laptop"},
            headers=headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Laptop"
        assert data["description"] == "Gaming laptop"
        assert "id" in data

    def test_read_items(self):
        """Test GET /items/ — mendapatkan daftar semua items."""
        headers = _get_admin_token()
        # Buat 2 item
        client.post(
            "/items/",
            json={"name": "Item A", "description": "Desc A"},
            headers=headers,
        )
        client.post(
            "/items/",
            json={"name": "Item B", "description": "Desc B"},
            headers=headers,
        )

        response = client.get("/items/")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2

    def test_read_item_by_id(self):
        """Test GET /items/{item_id} — mendapatkan item berdasarkan ID."""
        headers = _get_admin_token()
        create_resp = client.post(
            "/items/",
            json={"name": "Mouse", "description": "Wireless mouse"},
            headers=headers,
        )
        item_id = create_resp.json()["id"]

        response = client.get(f"/items/{item_id}")
        assert response.status_code == 200
        assert response.json()["name"] == "Mouse"

    def test_read_item_not_found(self):
        """Test GET /items/999 — item tidak ditemukan, return 404."""
        response = client.get("/items/999")
        assert response.status_code == 404
        assert response.json()["detail"] == "Item not found"

    def test_update_item(self):
        """Test PUT /items/{item_id} — admin dapat mengupdate item."""
        headers = _get_admin_token()
        create_resp = client.post(
            "/items/",
            json={"name": "Keyboard", "description": "Mechanical"},
            headers=headers,
        )
        item_id = create_resp.json()["id"]

        response = client.put(
            f"/items/{item_id}",
            json={"name": "Keyboard Pro", "description": "RGB Mechanical"},
            headers=headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Keyboard Pro"
        assert data["description"] == "RGB Mechanical"

    def test_delete_item(self):
        """Test DELETE /items/{item_id} — admin dapat menghapus item."""
        headers = _get_admin_token()
        create_resp = client.post(
            "/items/",
            json={"name": "Monitor", "description": "4K Monitor"},
            headers=headers,
        )
        item_id = create_resp.json()["id"]

        response = client.delete(f"/items/{item_id}", headers=headers)
        assert response.status_code == 200
        assert response.json()["detail"] == "Item deleted"

        # Pastikan item sudah tidak ada
        get_resp = client.get(f"/items/{item_id}")
        assert get_resp.status_code == 404


# ===========================================================================
# B. ALUR AUTENTIKASI — Register & Login (4 test)
# ===========================================================================


class TestAuthentication:
    """Test suite untuk alur autentikasi Register dan Login."""

    def test_register_user(self):
        """Test POST /register — registrasi user baru berhasil."""
        response = _register_user("newuser", "securepass123")
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "newuser"
        assert data["role"] == "user"
        assert "id" in data

    def test_register_duplicate_username(self):
        """Test POST /register — username duplikat ditolak (400)."""
        _register_user("duplicate", "pass123")
        response = _register_user("duplicate", "otherpass")
        assert response.status_code == 400
        assert response.json()["detail"] == "Username already registered"

    def test_login_success(self):
        """Test POST /login — login berhasil, mendapatkan token."""
        _register_user("loginuser", "mypassword")
        response = _login_user("loginuser", "mypassword")
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    def test_login_wrong_password(self):
        """Test POST /login — password salah, return 401."""
        _register_user("wrongpass_user", "correctpass")
        response = _login_user("wrongpass_user", "wrongpass")
        assert response.status_code == 401
        assert response.json()["detail"] == "Incorrect username or password"


# ===========================================================================
# C. PENGUJIAN RBAC — Access Denied (4 test)
# ===========================================================================


class TestRBAC:
    """Test suite untuk Role-Based Access Control (RBAC)."""

    def test_create_item_as_admin(self):
        """Test POST /items/ dengan token admin — berhasil (200)."""
        headers = _get_admin_token()
        response = client.post(
            "/items/",
            json={"name": "Admin Item", "description": "Created by admin"},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["name"] == "Admin Item"

    def test_create_item_as_user_denied(self):
        """Test POST /items/ dengan token user biasa — ditolak (403)."""
        headers = _get_user_token()
        response = client.post(
            "/items/",
            json={"name": "User Item", "description": "Should fail"},
            headers=headers,
        )
        assert response.status_code == 403
        assert response.json()["detail"] == "Admin access required"

    def test_delete_item_as_user_denied(self):
        """Test DELETE /items/{id} dengan token user biasa — ditolak (403)."""
        # Admin buat item dulu
        admin_headers = _get_admin_token()
        create_resp = client.post(
            "/items/",
            json={"name": "To Delete", "description": "Test"},
            headers=admin_headers,
        )
        item_id = create_resp.json()["id"]

        # User biasa coba hapus
        user_headers = _get_user_token()
        response = client.delete(f"/items/{item_id}", headers=user_headers)
        assert response.status_code == 403
        assert response.json()["detail"] == "Admin access required"

    def test_access_without_token(self):
        """Test POST /items/ tanpa token — ditolak (401)."""
        response = client.post(
            "/items/",
            json={"name": "No Auth", "description": "Should fail"},
        )
        assert response.status_code == 401
