"""接口与检索行为测试，对应 README 第 7 节验收项。

系统不设登录，所有请求直接调用；运行：python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path

from app import create_app, db
from app.seed import seed_file

ROOT = Path(__file__).resolve().parent.parent
SEED_PATH = ROOT / "seeds" / "seed.example.json"


class SuliaoAppTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test.sqlite3")
        self.app = create_app({"DB_PATH": self.db_path, "TESTING": True})
        with self.app.app_context():
            seed_file(db.get_db(), SEED_PATH)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    # ---------- 辅助 ----------

    def search(self, **params):
        return self.client.get("/api/products", query_string=params)

    def names(self, response) -> list[str]:
        return [item["name"] for item in response.get_json()["items"]]

    def post_product(self, payload: dict):
        """辅助：默认关联第一张商家卡片，满足「新增货品必须指定商家」。"""
        body = dict(payload)
        body.setdefault("merchant_id", 1)
        return self.client.post("/api/products", json=body)

    # ---------- 无登录访问 ----------

    def test_no_login_required(self) -> None:
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("塑胶原料", page.get_data(as_text=True))
        self.assertEqual(self.client.get("/api/products").status_code, 200)
        # 旧的登录地址不再返回 404，而是跳回首页，避免书签与缓存页打不开
        stale = self.client.get("/login?next=/")
        self.assertEqual(stale.status_code, 302)
        self.assertEqual(stale.headers["Location"], "/")
        followed = self.client.get("/login?next=/", follow_redirects=True)
        self.assertEqual(followed.status_code, 200)
        self.assertIn("塑胶原料", followed.get_data(as_text=True))

    def test_static_assets_are_versioned(self) -> None:
        # 资源 URL 带内容指纹，避免浏览器拿旧 app.js 跑新页面
        html = self.client.get("/").get_data(as_text=True)
        self.assertRegex(html, r"/static/app\.css\?v=[0-9a-f]{8}")
        self.assertRegex(html, r"/static/app\.js\?v=[0-9a-f]{8}")
        version = re.search(r"app\.js\?v=([0-9a-f]{8})", html).group(1)
        response = self.client.get(f"/static/app.js?v={version}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/javascript")
        # 读取正文并关闭响应，确保静态文件句柄被释放
        self.assertGreater(len(response.get_data()), 0)
        response.close()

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

    # ---------- 检索 ----------

    def test_chinese_fragment(self) -> None:
        response = self.search(q="半透明")
        self.assertEqual(self.names(response), ["ABS半透明增韧"])

    def test_multi_token_query(self) -> None:
        response = self.search(q="ABS 增韧")
        self.assertEqual(
            sorted(self.names(response)), sorted(["ABS增韧剂", "ABS半透明增韧"])
        )

    def test_model_forms(self) -> None:
        for term in ("UV-531", "uv531", "ＵＶ－５３１", "UV 531"):
            response = self.search(q=term)
            self.assertIn("UV-531", self.names(response), term)
            item = response.get_json()["items"][0]
            self.assertEqual(item["name"], "UV-531")
            self.assertEqual(item["price"], "48.60")

    def test_pinyin_and_initials(self) -> None:
        self.assertEqual(self.names(self.search(q="chuweiji")), ["除味剂"])
        self.assertEqual(self.names(self.search(q="cwj")), ["除味剂"])

    def test_unknown_query_returns_empty(self) -> None:
        response = self.search(q="不存在的料")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["total"], 0)
        self.assertEqual(response.get_json()["items"], [])

    def test_price_filter_params_are_ignored(self) -> None:
        # 价格区间筛选已下线：遗留的 min/max 参数既不报错也不生效
        base = self.search().get_json()["total"]
        for params in ({"min": "30", "max": "10"}, {"min": "abc"}, {"max": "1.005"}):
            response = self.search(**params)
            self.assertEqual(response.status_code, 200, params)
            self.assertEqual(response.get_json()["total"], base, params)
            self.assertNotIn("min", response.get_json()["query"])

    def test_timestamps_are_returned(self) -> None:
        item = self.search(per_page=1).get_json()["items"][0]
        for key in ("created_at", "updated_at"):
            self.assertRegex(item[key], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$")

        created = self.post_product({"name": "时间测试料", "price": "5"}
        ).get_json()
        self.assertEqual(created["created_at"], created["updated_at"])

        updated = self.client.put(
            f"/api/products/{created['id']}",
            json={"price": "6", "version": created["version"]},
        ).get_json()
        self.assertEqual(updated["created_at"], created["created_at"])
        self.assertGreaterEqual(updated["updated_at"], created["updated_at"])
        self.assertEqual(updated["version"], 2)

    def test_default_sort_is_recently_updated(self) -> None:
        data = self.search(per_page=200).get_json()
        self.assertEqual(data["sort"], "updated")
        keys = [(item["updated_at"], item["id"]) for item in data["items"]]
        self.assertEqual(keys, sorted(keys, reverse=True))

    def test_sort_price_ascending_and_stable(self) -> None:
        response = self.search(sort="price_asc", per_page=200)
        items = response.get_json()["items"]
        self.assertEqual(len(items), 20)
        prices = [item["price_fen_per_kg"] for item in items]
        self.assertEqual(prices, sorted(prices))
        ids = [item["id"] for item in items if item["price_fen_per_kg"] == 910]
        self.assertEqual(ids, sorted(ids))

    def test_sort_price_descending(self) -> None:
        items = self.search(sort="price_desc", per_page=200).get_json()["items"]
        prices = [item["price_fen_per_kg"] for item in items]
        self.assertEqual(prices, sorted(prices, reverse=True))

    def test_pagination(self) -> None:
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
        created = self.post_product({"name": "PC 阻燃 V0", "price": "25.5"})
        self.assertEqual(created.status_code, 201)
        item = created.get_json()
        self.assertEqual(item["name"], "PC 阻燃 V0")
        self.assertEqual(item["price"], "25.50")
        self.assertEqual(item["version"], 1)

        updated = self.client.put(
            f"/api/products/{item['id']}",
            json={"price": "26.00", "version": item["version"]},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["price"], "26.00")
        self.assertEqual(updated.get_json()["version"], 2)

        renamed = self.client.put(
            f"/api/products/{item['id']}",
            json={"name": "PC 阻燃 V0 高流动", "version": 2},
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(self.names(self.search(q="高流动")), ["PC 阻燃 V0 高流动"])

        deleted = self.client.delete(f"/api/products/{item['id']}?version=3")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.get_json()["deleted"], item["id"])
        self.assertEqual(self.search(q="高流动").get_json()["total"], 0)

    def test_duplicate_name_is_scoped_per_merchant(self) -> None:
        # 同一商家内重名拒绝
        first = self.post_product({"name": "同名测试料", "price": "1", "merchant_id": 1})
        self.assertEqual(first.status_code, 201)
        duplicate = self.post_product({"name": "同名测试料", "price": "2", "merchant_id": 1})
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.get_json()["error"], "duplicate_name")
        self.assertIn("该商家下已存在同名货品", duplicate.get_json()["message"])

        # 规范化后相同也算重名
        normalized = self.post_product({"name": "同名 测试料", "price": "2", "merchant_id": 1})
        self.assertEqual(normalized.status_code, 409)

        # 不同商家可以同名
        other = self.post_product({"name": "同名测试料", "price": "3", "merchant_id": 2})
        self.assertEqual(other.status_code, 201)
        self.assertEqual(other.get_json()["name"], "同名测试料")
        self.assertEqual(other.get_json()["merchant_id"], 2)

    def test_field_validation(self) -> None:
        cases = [
            ({"name": "", "price": "10"}, "name"),
            ({"name": "   ", "price": "10"}, "name"),
            ({"name": "测试料", "price": ""}, "price"),
            ({"name": "测试料", "price": "-1"}, "price"),
            ({"name": "测试料", "price": "1.005"}, "price"),
            ({"name": "测试料", "price": "abc"}, "price"),
        ]
        for payload, field in cases:
            response = self.post_product(payload)
            self.assertEqual(response.status_code, 400, payload)
            self.assertIn(field, response.get_json()["fields"], payload)

    def test_fullwidth_parentheses_preserved_and_searchable(self) -> None:
        created = self.post_product({"name": "POM增韧（何川）", "price": "19"}
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.get_json()["name"], "POM增韧（何川）")
        self.assertEqual(self.names(self.search(q="POM增韧(何川)")), ["POM增韧（何川）"])
        self.assertEqual(self.names(self.search(q="何川")), ["POM增韧（何川）"])
        duplicate = self.post_product({"name": "POM增韧(何川)", "price": "20"}
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_price_accepts_comma_decimal_separator(self) -> None:
        # iOS/Android 数字键盘在部分区域用逗号做小数点
        cases = [
            ("1,8", "1.80"),
            ("1,80", "1.80"),
            ("１２，５", "12.50"),
            ("1,000", "1000.00"),
            ("1,234.5", "1234.50"),
            ("1.234,56", "1234.56"),
        ]
        for index, (raw, expected) in enumerate(cases):
            response = self.post_product({"name": f"逗号测试{index}", "price": raw}
            )
            self.assertEqual(response.status_code, 201, raw)
            self.assertEqual(response.get_json()["price"], expected, raw)

        bad = self.post_product({"name": "逗号精度测试", "price": "1,2345"}
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("price", bad.get_json()["fields"])

    def test_zero_price_allowed(self) -> None:
        response = self.post_product({"name": "样品料", "price": "0"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["price"], "0.00")

    def test_version_conflict(self) -> None:
        created = self.post_product({"name": "PA66 增强", "price": "30"}
        ).get_json()
        first = self.client.put(
            f"/api/products/{created['id']}",
            json={"price": "31", "version": created["version"]},
        )
        self.assertEqual(first.status_code, 200)
        stale = self.client.put(
            f"/api/products/{created['id']}",
            json={"price": "32", "version": created["version"]},
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.get_json()["error"], "version_conflict")

        stale_delete = self.client.delete(
            f"/api/products/{created['id']}?version={created['version']}"
        )
        self.assertEqual(stale_delete.status_code, 409)

    def test_missing_product_returns_404(self) -> None:
        response = self.client.put("/api/products/9999", json={"price": "1", "version": 1})
        self.assertEqual(response.status_code, 404)

    def test_empty_catalog_stays_empty(self) -> None:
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

    # ---------- 商家卡片 ----------

    def test_merchants_seeded(self) -> None:
        data = self.client.get("/api/merchants").get_json()
        self.assertEqual(data["total"], 3)
        self.assertEqual([m["name"] for m in data["items"]], ["商家 1", "商家 2", "商家 3"])

    def test_merchant_crud(self) -> None:
        created = self.client.post("/api/merchants", json={"name": "华东原料"})
        self.assertEqual(created.status_code, 201)
        item = created.get_json()
        self.assertEqual(item["name"], "华东原料")
        self.assertEqual(item["version"], 1)

        duplicate = self.client.post("/api/merchants", json={"name": "商家 1"})
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.get_json()["error"], "duplicate_name")

        normalized_duplicate = self.client.post("/api/merchants", json={"name": "商家1"})
        self.assertEqual(normalized_duplicate.status_code, 409)

        blank = self.client.post("/api/merchants", json={"name": "   "})
        self.assertEqual(blank.status_code, 400)
        self.assertIn("name", blank.get_json()["fields"])

        renamed = self.client.put(
            f"/api/merchants/{item['id']}", json={"name": "华东原料商行", "version": 1}
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.get_json()["name"], "华东原料商行")
        self.assertEqual(renamed.get_json()["version"], 2)

        stale = self.client.put(
            f"/api/merchants/{item['id']}", json={"name": "冲突名称", "version": 1}
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.get_json()["error"], "version_conflict")

        deleted = self.client.delete(f"/api/merchants/{item['id']}?version=2")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get("/api/merchants").get_json()["total"], 3)

    def test_product_merchant_link(self) -> None:
        merchants = self.client.get("/api/merchants").get_json()["items"]
        first, second = merchants[0], merchants[1]

        created = self.post_product(
            {"name": "关联测试料", "price": "3.20", "merchant_id": first["id"]}
        )
        self.assertEqual(created.status_code, 201)
        item = created.get_json()
        self.assertEqual(item["merchant_id"], first["id"])
        self.assertEqual(item["merchant_name"], first["name"])

        listed = [p for p in self.search(per_page=200).get_json()["items"] if p["id"] == item["id"]][0]
        self.assertEqual(listed["merchant_name"], first["name"])

        changed = self.client.put(
            f"/api/products/{item['id']}",
            json={"version": item["version"], "merchant_id": second["id"]},
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.get_json()["merchant_name"], second["name"])

        # 商家必填：不允许改成「未指定」
        blocked = self.client.put(
            f"/api/products/{item['id']}", json={"version": 2, "merchant_id": None}
        )
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(blocked.get_json()["fields"]["merchant_id"], "请选择商家")

        invalid = self.post_product({"name": "无效商家料", "price": "1", "merchant_id": 9999})
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("merchant_id", invalid.get_json()["fields"])

        missing = self.client.post("/api/products", json={"name": "无商家料", "price": "2"})
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.get_json()["fields"]["merchant_id"], "请选择商家")

    def test_merchant_delete_blocked_when_in_use(self) -> None:
        merchant = self.client.get("/api/merchants").get_json()["items"][0]
        self.post_product({"name": "占用商家料", "price": "1", "merchant_id": merchant["id"]})

        blocked = self.client.delete(
            f"/api/merchants/{merchant['id']}?version={merchant['version']}"
        )
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.get_json()["error"], "merchant_in_use")
        self.assertIn("还有 1 条货品", blocked.get_json()["message"])

    def test_sort_drawer_is_collapsed_by_default(self) -> None:
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="sort-drawer"', html)
        self.assertNotIn('<details class="sort-drawer" id="sort-drawer" open', html)
        self.assertIn('id="sort-current"', html)
        self.assertIn('id="sort"', html)

    def test_toast_region_for_duplicate_name(self) -> None:
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="toast"', html)
        self.assertIn('popover="manual"', html)
        self.assertIn('role="alert"', html)

    def test_time_column_shows_single_timestamp(self) -> None:
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn('<th scope="col" class="time-col">时间</th>', html)
        # 弹窗仍保留两段时间，用于核对
        self.assertIn('id="meta-created"', html)
        self.assertIn('id="meta-updated"', html)

    def test_merchant_layout_order(self) -> None:
        html = self.client.get("/").get_data(as_text=True)
        # 商家区在搜索框上方、货品列表之前
        self.assertLess(html.index('id="merchant-grid"'), html.index('class="panel search"'))
        self.assertLess(html.index('class="panel search"'), html.index('id="list"'))
        # 弹窗里商家下拉在进货价之后
        self.assertLess(html.index('id="edit-price"'), html.index('id="edit-merchant"'))

    def test_index_has_merchant_cards(self) -> None:
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="merchant-grid"', html)
        self.assertIn("新增商家", html)
        self.assertIn("merchants.js", html)
        # 标题旁的折叠开关
        self.assertIn('id="merchants-toggle"', html)
        self.assertIn('aria-expanded="true"', html)
        self.assertIn('aria-controls="merchant-grid"', html)
        # 新增/编辑货品的商家下拉
        self.assertIn('id="edit-merchant"', html)
        self.assertIn("未指定商家", html)

    # ---------- 健康检查与响应头 ----------

    def test_additives_feature_is_gone(self) -> None:
        self.assertEqual(self.client.get("/additives").status_code, 404)
        self.assertEqual(self.client.get("/additives/data.json").status_code, 404)
        index = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("助剂速查", index)
        self.assertNotIn('href="/additives"', index)

    def test_health(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok", "db": "ok", "products": 20})
        self.assertEqual(self.client.get("/api/health").get_json()["products"], 20)

    def test_security_headers(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        # 页面不缓存，避免旧 HTML 与新脚本错配
        self.assertIn("no-store", response.headers["Cache-Control"])


if __name__ == "__main__":
    unittest.main()

