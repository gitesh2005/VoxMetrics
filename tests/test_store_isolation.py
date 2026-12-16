import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import database as db, main, ai_pipeline as ai


class MultiTenantIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        folder = Path(self.temp_dir.name)
        self.patch_data = patch.object(db, "DATA_DIR", folder)
        self.patch_db = patch.object(db, "DB_PATH", folder / "test_voxmetrics.db")
        self.patch_data.start()
        self.patch_db.start()
        db.init_db()

    def tearDown(self):
        self.patch_db.stop()
        self.patch_data.stop()
        self.temp_dir.cleanup()

    def test_demo_store_seeding(self):
        # shop_id = 1 (Demo Store) has demo Khata customers and units_sold > 0
        ledger = db.get_khata_ledger(1)
        self.assertEqual(len(ledger), 3)
        names = {r["customer_name"] for r in ledger}
        self.assertEqual(names, {"Ramesh", "Meena", "Suresh"})

        inv = db.get_inventory(1)
        self.assertGreater(len(inv), 0)
        self.assertTrue(any(row["units_sold"] > 0 for row in inv))

        logs = db.get_activity_logs(1)
        self.assertTrue(any(log["action_type"] == "WELCOME" for log in logs))

    def test_new_shop_registration_isolation(self):
        # Register shop 2
        shop_id = db.register_shop("9998887770", "Pooja Provision Store", "pass123")
        self.assertGreater(shop_id, 1)

        # 1. Clean empty inventory for new shop
        inv = db.get_inventory(shop_id)
        self.assertEqual(inv, [])

        # 2. khata_ledger completely empty
        khata = db.get_khata_ledger(shop_id)
        self.assertEqual(khata, [])

        # 3. Single [AUTH] welcome entry in activity_logs
        logs = db.get_activity_logs(shop_id)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["action_type"], "[AUTH]")
        self.assertIn("Welcome to VoxMetrics", logs[0]["summary"])

        # 4. Demo store (shop 1) unaffected
        self.assertEqual(len(db.get_khata_ledger(1)), 3)
        self.assertTrue(any(r["units_sold"] > 0 for r in db.get_inventory(1)))

    def test_helpers_require_shop_id(self):
        # All helpers must require shop_id (no default fallback)
        helpers = [
            (db.get_inventory, ()),
            (db.get_khata_ledger, ()),
            (db.get_activity_logs, ()),
            (db.get_recent_logs, ()),
            (db.run_analytics_query, ("SELECT item_name, quantity FROM inventory",)),
            (db.delete_khata_customer, (1,)),
        ]
        for fn, args in helpers:
            with self.subTest(fn=fn.__name__):
                with self.assertRaises(TypeError):
                    fn(*args)

        with self.assertRaises(TypeError):
            db.update_khata("Ramesh", "4521", 100, "UDHAAR")

        with self.assertRaises(TypeError):
            db.create_inventory_item(item_name="soap", quantity=10, unit="pieces", price_per_unit=25)

        with self.assertRaises(TypeError):
            db.update_item_price(item_name="rice", new_price=60)

        with self.assertRaises(TypeError):
            db.save_customer_details(customer_name="Ramesh", last4_digits="4521")

        with self.assertRaises(TypeError):
            db.lookup_customer(customer_name="Ramesh", last4_digits="4521")

    def test_cross_shop_mutation_and_query_isolation(self):
        shop2_id = db.register_shop("9111111111", "Shop Two", "pass123")
        shop3_id = db.register_shop("9222222222", "Shop Three", "pass123")

        # Add customer to Shop 2
        db.update_khata("Anita", "1234", 500, "UDHAAR", shop_id=shop2_id)
        db.save_customer_details(shop2_id, "Anita", "1234", customer_phone="9111111234", details="VIP customer")

        # Verify Shop 2 has Anita
        cust2 = db.lookup_customer(shop2_id, "Anita", "1234")
        self.assertIsNotNone(cust2)
        self.assertEqual(cust2["balance"], 500)
        self.assertIn("VIP customer", cust2["notes"])

        # Verify Shop 1 and Shop 3 do NOT see Anita
        self.assertIsNone(db.lookup_customer(1, "Anita", "1234"))
        self.assertIsNone(db.lookup_customer(shop3_id, "Anita", "1234"))
        self.assertEqual(len(db.get_khata_ledger(shop3_id)), 0)
        self.assertEqual(len(db.get_khata_ledger(1)), 3)

        # Add item and mutate inventory in Shop 2: create 100 sugar, then sell 10 sugar
        db.create_inventory_item(shop2_id, "sugar", 100, "kg", 45)
        db.update_inventory(shop2_id, "sugar", 10, is_sale=True)
        s2_sugar = next(r for r in db.get_inventory(shop2_id) if r["item_name"] == "sugar")
        self.assertEqual(s2_sugar["quantity"], 90)
        self.assertEqual(s2_sugar["units_sold"], 10)

        # Verify Shop 1 sugar and Shop 3 inventory untouched
        s1_sugar = next(r for r in db.get_inventory(1) if r["item_name"] == "sugar")
        self.assertEqual(db.get_inventory(shop3_id), [])
        self.assertEqual(s1_sugar["quantity"], 100)
        self.assertEqual(s1_sugar["units_sold"], 60)

        # Analytics query isolation
        chart_s2 = db.run_analytics_query("SELECT item_name AS label, units_sold AS value FROM inventory WHERE item_name='sugar'", shop2_id)
        chart_s3 = db.run_analytics_query("SELECT item_name AS label, units_sold AS value FROM inventory WHERE item_name='sugar'", shop3_id)
        chart_s1 = db.run_analytics_query("SELECT item_name AS label, units_sold AS value FROM inventory WHERE item_name='sugar'", 1)
        self.assertEqual(chart_s2[0]["value"], 10)
        self.assertEqual(chart_s3, [])
        self.assertEqual(chart_s1[0]["value"], 60)

        # Delete customer cross-tenant protection
        khata2_id = cust2["id"]
        # Attempt to delete Shop 2's customer using Shop 1 or Shop 3 shop_id
        self.assertIsNone(db.delete_khata_customer(1, khata2_id))
        self.assertIsNone(db.delete_khata_customer(shop3_id, khata2_id))
        self.assertIsNotNone(db.lookup_customer(shop2_id, "Anita", "1234"))

        # Successfully delete with correct shop_id
        deleted = db.delete_khata_customer(shop2_id, khata2_id)
        self.assertEqual(deleted["customer_name"], "Anita")
        self.assertIsNone(db.lookup_customer(shop2_id, "Anita", "1234"))

    def test_api_routes_enforce_shop_isolation(self):
        with TestClient(main.app) as client:
            # Login as demo store
            demo_res = client.post("/api/auth/login", json={"phone": "9876543210", "password": "1234"})
            self.assertEqual(demo_res.status_code, 200)
            demo_token = demo_res.json()["token"]

            # Register brand new shop
            otp_res = client.post("/api/auth/send-otp", json={"phone": "9333333333"})
            reg_res = client.post("/api/auth/register", json={
                "phone": "9333333333",
                "otp": otp_res.json()["otp_demo"],
                "shop_name": "Modern Kirana",
                "password": "secure"
            })
            self.assertEqual(reg_res.status_code, 200)
            new_token = reg_res.json()["token"]

            # Query inventory with new shop's token
            client.headers["Authorization"] = f"Bearer {new_token}"
            inv_res = client.get("/api/inventory")
            self.assertEqual(inv_res.status_code, 200)
            data = inv_res.json()
            self.assertEqual(data["shop_name"], "Modern Kirana")
            self.assertEqual(data["inventory"], [])
            self.assertEqual(data["khata"], [])
            self.assertEqual(len(data["logs"]), 1)
            self.assertEqual(data["logs"][0]["action_type"], "[AUTH]")

            # Query inventory with demo store's token
            client.headers["Authorization"] = f"Bearer {demo_token}"
            demo_inv = client.get("/api/inventory").json()
            self.assertEqual(demo_inv["shop_name"], "Gupta Kirana Store")
            self.assertEqual(len(demo_inv["khata"]), 3)
            self.assertTrue(any(item["units_sold"] > 0 for item in demo_inv["inventory"]))

    def test_direct_signup_with_email_username_phone_and_persistent_sessions(self):
        with TestClient(main.app) as client:
            # 1. Direct email signup without OTP
            email_res = client.post("/api/auth/register", json={
                "identifier": "Rahul.Shop@Example.COM",
                "shop_name": "Rahul Supermart",
                "password": "password123",
            })
            self.assertEqual(email_res.status_code, 200)
            email_token = email_res.json()["token"]

            # Login case-insensitively with email
            login_email = client.post("/api/auth/login", json={
                "identifier": "rahul.shop@example.com",
                "password": "password123",
            })
            self.assertEqual(login_email.status_code, 200)
            self.assertEqual(login_email.json()["shop_name"], "Rahul Supermart")

            # Duplicate email rejected with 409
            dup_email = client.post("/api/auth/register", json={
                "identifier": "rahul.shop@example.com",
                "shop_name": "Duplicate",
                "password": "password123",
            })
            self.assertEqual(dup_email.status_code, 409)

            # 2. Direct username signup without OTP
            user_res = client.post("/api/auth/register", json={
                "identifier": "anita_kirana",
                "shop_name": "Anita Store",
                "password": "pass1234",
            })
            self.assertEqual(user_res.status_code, 200)
            login_user = client.post("/api/auth/login", json={
                "identifier": "ANITA_KIRANA",
                "password": "pass1234",
            })
            self.assertEqual(login_user.status_code, 200)
            self.assertEqual(login_user.json()["shop_name"], "Anita Store")

            # 3. Direct phone signup with +91 formatting without OTP
            phone_res = client.post("/api/auth/register", json={
                "identifier": "+91 98765-00112",
                "shop_name": "Verma Mart",
                "password": "pass1234",
            })
            self.assertEqual(phone_res.status_code, 200)
            login_phone = client.post("/api/auth/login", json={
                "identifier": "9876500112",
                "password": "pass1234",
            })
            self.assertEqual(login_phone.status_code, 200)

            # 4. Short password and invalid identifier rejected with 400
            self.assertEqual(client.post("/api/auth/register", json={
                "identifier": "bad_pass_user",
                "shop_name": "Test",
                "password": "12",
            }).status_code, 400)
            self.assertEqual(client.post("/api/auth/register", json={
                "identifier": "12345",
                "shop_name": "Test",
                "password": "pass1234",
            }).status_code, 400)

            # 5. Sessions are persisted in SQLite and survive across client instances
            with TestClient(main.app) as fresh_client:
                res = fresh_client.get("/api/inventory", headers={"Authorization": f"Bearer {email_token}"})
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.json()["shop_name"], "Rahul Supermart")

    def test_legacy_shops_table_migrates_for_username_signup(self):
        with tempfile.TemporaryDirectory() as legacy_dir:
            legacy_db = Path(legacy_dir) / "legacy.db"
            with closing(sqlite3.connect(legacy_db)) as conn, conn:
                conn.execute("""CREATE TABLE shops (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone TEXT UNIQUE NOT NULL,
                    shop_name TEXT,
                    password_hash TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
                conn.execute(
                    "INSERT INTO shops(id,phone,shop_name,password_hash) VALUES (1,?,?,?)",
                    ("9876543210", "Gupta Kirana Store", db.password_hash("1234")),
                )
            with patch.object(db, "DATA_DIR", Path(legacy_dir)), patch.object(db, "DB_PATH", legacy_db):
                db.init_db()
                new_id = db.register_shop("migrated@example.com", "Migrated Shop", "pass1234")
                self.assertGreater(new_id, 1)
                self.assertIsNotNone(db.authenticate_shop("9876543210", "1234"))
                self.assertIsNotNone(db.authenticate_shop("migrated@example.com", "pass1234"))


if __name__ == "__main__":
    unittest.main()
