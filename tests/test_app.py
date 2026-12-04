"""接口与检索行为测试，对应 README 第 7 节验收项。

运行：python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from app import auth, create_app, db
from app.seed import seed_file

ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = ROOT / "seeds" / "seed.example.json"


class SuliaoAppTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test.sqlite3")
        self.app = create_app(
            {
                "DB_PATH": self.db_path,
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "LOGIN_MAX_FAILURES": 50,
                "ADMIN_PASSWORD_HASH": auth.hash_password("admin-pass"),
            }
        )
        with self.app.app_context():
            seed_file(db.get_db(), SEED_PATH)
        auth.reset_failures()
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    # ---------- 辅助 ----------

    def csrf(self) -> str:
        with self.client.session_transaction() as session:
            return session.get("csrf")

    def login(self) -> None:
        self.client.get("/login")
        response = self.client.post(
            "/login",
            data={"password": "admin-pass", "csrf_token": self.csrf()},
        )
        self.assertEqual(response.status_code, 303, response.data[:200])

    def headers(self) -> dict:
        return {"X-CSRF-Token": self.csrf()}

    def search(self, **params):
        response = self.client.get("/api/products", query_string=params)
        return response

    def names(self, response) -> list[str]:
        return [item["name"] for item in response.get_json()["items"]]

    # ---------- 初始化数据 ----------

    def test_seed_imports_pack_once(self) -> None:
        with self.app.app_context():
            conn = db.get_db()
            self.assertEqual(db.count_products(conn), 20)
            self.assertEqual(db.get_meta(conn, "seed_version"), "example-1")
            self.assertEqual(db.get_meta(conn, "seed_count"), "20")
            result = seed_file(conn, SEED_PATH)
            self.assertEqual(result["status"], "skipped")
            self.assertEqual(db.count_products(conn), 20)

    def test_seed_rejects_wrong_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conn = db.connect(os.path.join(tmp, "fresh.sqlite3"))
            try:
                db.apply_migrations(conn)
                with self.assertRaises(ValueError):
                    seed_file(conn, SEED_PATH, expect_count=105)
                self.assertEqual(db.count_products(conn), 0)
                self.assertIsNone(db.get_meta(conn, "seed_version"))
            finally:
                conn.close()

    def test_seed_is_atomic_on_bad_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pack = Path(tmp) / "bad.json"
            pack.write_text(
                '{"products":[{"name":"甲","price":"1.00"},{"name":"乙","price":"-1"}]}',
                encoding="utf-8",
            )
            conn = db.connect(os.path.join(tmp, "bad.sqlite3"))
            try:
                db.apply_migrations(conn)
                with self.assertRaises(ValueError):
                    seed_file(conn, pack)
                self.assertEqual(db.count_products(conn), 0)
            finally:
                conn.close()

    # ---------- 登录与会话 ----------

    def test_requires_login(self) -> None:
        response = self.client.get("/api/products")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "unauthorized")
        page = self.client.get("/")
        self.assertEqual(page.status_code, 302)
        self.assertIn("/login", page.headers["Location"])

    def test_login_rejects_wrong_password(self) -> None:
        self.client.get("/login")
        response = self.client.post(
            "/login", data={"password": "wrong", "csrf_token": self.csrf()}
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("密码不正确", response.get_data(as_text=True))

    def test_login_and_logout(self) -> None:
        self.login()
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/products").status_code, 200)
        response = self.client.post("/logout", data={"csrf_token": self.csrf()})
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.client.get("/api/products").status_code, 401)

    def test_write_requires_csrf(self) -> None:
        self.login()
        response = self.client.post(
            "/api/products", json={"name": "测试料", "price": "1.00"}
        )
        self.assertEqual(response.status_code, 403)

    # ---------- 检索 ----------

    def test_chinese_fragment(self) -> None:
        self.login()
        response = self.search(q="半透明")
        self.assertEqual(self.names(response), ["ABS半透明增韧"])

    def test_multi_token_query(self) -> None:
        self.login()
        response = self.search(q="ABS 增韧")
        self.assertEqual(
            sorted(self.names(response)), sorted(["ABS增韧剂", "ABS半透明增韧"])
        )

    def test_model_forms(self) -> None:
        self.login()
        for term in ("UV-531", "uv531", "ＵＶ－５３１", "UV 531"):
            response = self.search(q=term)
            self.assertIn("UV-531", self.names(response), term)
            item = response.get_json()["items"][0]
            self.assertEqual(item["name"], "UV-531")
            self.assertEqual(item["price"], "48.60")

    def test_pinyin_and_initials(self) -> None:
        self.login()
        self.assertEqual(self.names(self.search(q="chuweiji")), ["除味剂"])
        self.assertEqual(self.names(self.search(q="cwj")), ["除味剂"])

    def test_unknown_query_returns_empty(self) -> None:
        self.login()
        response = self.search(q="不存在的料")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["total"], 0)
        self.assertEqual(response.get_json()["items"], [])

    def test_price_range_is_inclusive(self) -> None:
        self.login()
        response = self.search(min="48.6", max="48.6")
        self.assertEqual(self.names(response), ["UV-531"])
        response = self.search(min="19.50", max="22.00")
        self.assertEqual(
            sorted(self.names(response)), sorted(["除味剂", "钛白粉金红石型", "ABS阻燃V0"])
        )

    def test_price_range_validation(self) -> None:
        self.login()
        response = self.search(min="30", max="10")
        self.assertEqual(response.status_code, 400)
        self.assertIn("min", response.get_json()["fields"])

        response = self.search(min="abc")
        self.assertEqual(response.status_code, 400)
        self.assertIn("min", response.get_json()["fields"])

        response = self.search(max="1.005")
        self.assertEqual(response.status_code, 400)
        self.assertIn("max", response.get_json()["fields"])

    def test_sort_price_ascending_and_stable(self) -> None:
        self.login()
        response = self.search(sort="price_asc", per_page=200)
        items = response.get_json()["items"]
        self.assertEqual(len(items), 20)
        prices = [item["price_fen_per_kg"] for item in items]
        self.assertEqual(prices, sorted(prices))
        ids = [item["id"] for item in items if item["price_fen_per_kg"] == 910]
        self.assertEqual(ids, sorted(ids))

    def test_sort_price_descending(self) -> None:
        self.login()
        items = self.search(sort="price_desc", per_page=200).get_json()["items"]
        prices = [item["price_fen_per_kg"] for item in items]
        self.assertEqual(prices, sorted(prices, reverse=True))

    def test_pagination(self) -> None:
        self.login()
        first = self.search(per_page=5, page=1).get_json()
        second = self.search(per_page=5, page=2).get_json()
        self.assertEqual(first["pages"], 4)
        self.assertEqual(len(first["items"]), 5)
        self.assertNotEqual(
            [item["id"] for item in first["items"]],
            [item["id"] for item in second["items"]],
        )

    # ---------- 维护 ----------

    def test_create_update_delete_cycle(self) -> None:
        self.login()
        created = self.client.post(
            "/api/products",
            json={"name": "PC 阻燃 V0", "price": "25.5"},
            headers=self.headers(),
        )
        self.assertEqual(created.status_code, 201)
        item = created.get_json()
        self.assertEqual(item["name"], "PC 阻燃 V0")
        self.assertEqual(item["price"], "25.50")
        self.assertEqual(item["version"], 1)

        updated = self.client.put(
            f"/api/products/{item['id']}",
            json={"price": "26.00", "version": item["version"]},
            headers=self.headers(),
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["price"], "26.00")
        self.assertEqual(updated.get_json()["version"], 2)

        renamed = self.client.put(
            f"/api/products/{item['id']}",
            json={"name": "PC 阻燃 V0 高流动", "version": 2},
            headers=self.headers(),
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(self.names(self.search(q="高流动")), ["PC 阻燃 V0 高流动"])

        deleted = self.client.delete(
            f"/api/products/{item['id']}?version=3", headers=self.headers()
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.get_json()["deleted"], item["id"])
        self.assertEqual(self.search(q="高流动").get_json()["total"], 0)

    def test_duplicate_name_returns_409(self) -> None:
        self.login()
        response = self.client.post(
            "/api/products", json={"name": "UV 531", "price": "50"}, headers=self.headers()
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["error"], "duplicate_name")
        self.assertIn("UV-531", response.get_json()["message"])

    def test_field_validation(self) -> None:
        self.login()
        cases = [
            ({"name": "", "price": "10"}, "name"),
            ({"name": "   ", "price": "10"}, "name"),
            ({"name": "测试料", "price": ""}, "price"),
            ({"name": "测试料", "price": "-1"}, "price"),
            ({"name": "测试料", "price": "1.005"}, "price"),
            ({"name": "测试料", "price": "abc"}, "price"),
        ]
        for payload, field in cases:
            response = self.client.post("/api/products", json=payload, headers=self.headers())
            self.assertEqual(response.status_code, 400, payload)
            self.assertIn(field, response.get_json()["fields"], payload)

    def test_zero_price_allowed(self) -> None:
        self.login()
        response = self.client.post(
            "/api/products", json={"name": "样品料", "price": "0"}, headers=self.headers()
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["price"], "0.00")

    def test_version_conflict(self) -> None:
        self.login()
        created = self.client.post(
            "/api/products", json={"name": "PA66 增强", "price": "30"}, headers=self.headers()
        ).get_json()
        first = self.client.put(
            f"/api/products/{created['id']}",
            json={"price": "31", "version": created["version"]},
            headers=self.headers(),
        )
        self.assertEqual(first.status_code, 200)
        stale = self.client.put(
            f"/api/products/{created['id']}",
            json={"price": "32", "version": created["version"]},
            headers=self.headers(),
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.get_json()["error"], "version_conflict")

        stale_delete = self.client.delete(
            f"/api/products/{created['id']}?version={created['version']}", headers=self.headers()
        )
        self.assertEqual(stale_delete.status_code, 409)

    def test_missing_product_returns_404(self) -> None:
        self.login()
        response = self.client.put(
            "/api/products/9999", json={"price": "1", "version": 1}, headers=self.headers()
        )
        self.assertEqual(response.status_code, 404)

    def test_empty_catalog_stays_empty(self) -> None:
        self.login()
        with self.app.app_context():
            conn = db.get_db()
            conn.execute("DELETE FROM products")
            self.assertEqual(db.count_products(conn), 0)
        response = self.search()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["total"], 0)
        with self.app.app_context():
            conn = db.get_db()
            self.assertEqual(seed_file(conn, SEED_PATH)["status"], "skipped")
            self.assertEqual(db.count_products(conn), 0)

    # ---------- 健康检查 ----------

    def test_health(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok", "db": "ok", "products": 20})
        self.assertEqual(self.client.get("/api/health").get_json()["products"], 20)

    def test_security_headers(self) -> None:
        self.login()
        response = self.client.get("/")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")


if __name__ == "__main__":
    unittest.main()
