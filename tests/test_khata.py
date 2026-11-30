import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import ai_pipeline as ai, database as db, main


class KhataTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(db, "DATA_DIR", folder))
        self.enterContext(patch.object(db, "DB_PATH", folder / "test.db"))
        with closing(sqlite3.connect(db.DB_PATH)) as conn, conn:
            conn.execute("""CREATE TABLE inventory (id INTEGER PRIMARY KEY, item_name TEXT UNIQUE,
                         quantity REAL, unit TEXT, price REAL, units_sold REAL)""")
            conn.execute("INSERT INTO inventory VALUES (1, 'rice', 37, 'kg', 45, 12)")
        db.initialize_database()

    def test_migration_concurrent_credits_and_jama(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: db.update_khata("  ramesh ", "4521", 1.25, "UDHAAR", shop_id=1), range(8)))
        db.initialize_database()
        ledger = db.get_khata_ledger(1)
        self.assertEqual(len(ledger), 3)
        self.assertEqual(next(r for r in ledger if r["customer_name"] == "Ramesh")["balance"], 460)
        self.assertEqual(db.update_khata("Ramesh", "4521", 500, "JAMA", shop_id=1)["balance"], 0)
        self.assertEqual(db.update_khata("Ramesh", "0021", 10, "UDHAAR", shop_id=1)["balance"], 10)
        logs = db.get_recent_logs(2, shop_id=1)
        self.assertEqual([r["action_type"] for r in logs], ["UDHAAR", "JAMA"])
        rice, = db.read_inventory(1)
        self.assertEqual((rice["quantity"], rice["price"], rice["units_sold"]), (37, 45, 12))

    def test_inventory_batch_logs_and_rollback(self):
        command = "add two rice and set price to 50"
        db.update_inventory_batch([("rice", 2, "ADD"), ("rice", 50, "UPDATE_PRICE")], raw_command=command, shop_id=1)
        logs = db.get_recent_logs(shop_id=1)
        self.assertEqual([(row["action_type"], row["raw_command"]) for row in logs],
                         [("UPDATE_PRICE", command), ("ADD", command), ("WELCOME", "")])
        with self.assertRaises(db.UnknownInventoryItem):
            db.update_inventory_batch([("rice", 5, "SELL"), ("missing", 3, "SELL")], shop_id=1)
        self.assertEqual(db.get_recent_logs(shop_id=1), logs)
        self.assertEqual(db.read_inventory(1)[0]["quantity"], 39)

    def test_guardrails_leave_both_tables_untouched(self):
        initial = db.get_khata_ledger(1)
        for changes, command in [
            ({"customer_name": ""}, "Add 50 udhaar to 4521"),
            ({"last4_digits": None}, "Add 50 udhaar to Ramesh"),
            ({"last4_digits": "521"}, "Ramesh 521 udhaar 50"),
            ({"amount": None}, "Ramesh 4521 udhaar"),
            ({"amount": -5}, "Ramesh 4521 udhaar -5"),
            ({"amount": 0}, "Ramesh 4521 udhaar 0"),
            ({"amount": 4521}, "Ramesh 4521 udhaar"),
            ({}, "Ramesh udhaar 50"),
        ]:
            with self.subTest(command=command):
                entry = dict(customer_name="Ramesh", last4_digits="4521", amount=50, mode="UDHAAR")
                decision = ai.Decision(intent="KHATA_UPDATE", khata={**entry, **changes})
                ai.execute_decision(decision, command, shop_id=1)
                self.assertEqual(decision.intent, "INCOMPLETE_INPUT")
        self.assertEqual(db.get_khata_ledger(1), initial)
        self.assertEqual([r["action_type"] for r in db.get_recent_logs(shop_id=1)], ["WELCOME"])

    def test_failed_ledger_reads_return_lists(self):
        with patch.object(db, "DB_PATH", db.DB_PATH.parent / "absent" / "shop.db"), self.assertLogs("voxmetrics"):
            self.assertEqual(db.get_khata_ledger(1), [])
            self.assertEqual(db.get_recent_logs(shop_id=1), [])

    def test_registration_lock_and_store_isolation(self):
        with TestClient(main.app) as client:
            for path in ("process-command", "voice-command"):
                self.assertEqual(client.post("/api/" + path, json={}).status_code, 401)
            self.assertEqual(client.get("/api/inventory").status_code, 401)
            credentials = {"phone": "9000000001", "password": "secret"}
            issued = client.post("/api/auth/send-otp", json={"phone": credentials["phone"]}).json()
            self.assertFalse(issued["is_registered"])
            registration = {**credentials, "shop_name": "New Shop", "otp": issued["otp_demo"]}
            wrong = "0000" if issued["otp_demo"] != "0000" else "1111"
            self.assertEqual(client.post("/api/auth/register", json={**registration, "otp": wrong}).status_code, 400)
            token = client.post("/api/auth/register", json=registration).json()["token"]
            self.assertEqual(client.post("/api/auth/register", json=registration).status_code, 400)
            client.headers["Authorization"] = "Bearer " + token
            snapshot = client.get("/api/inventory").json()
            self.assertEqual(snapshot["inventory"], [])
            self.assertEqual(snapshot["khata"], [])
            shop_id = db.find_shop(credentials["phone"])["id"]
            self.assertNotEqual(db.find_shop(credentials["phone"])["password_hash"], credentials["password"])
            db.create_inventory_item(shop_id, "rice", 80, "kg", 55)
            db.update_inventory_batch([("rice", 3, "SELL"), ("rice", 67, "UPDATE_PRICE")], shop_id=shop_id)
            query = "SELECT item_name, quantity FROM inventory WHERE item_name='rice'"
            self.assertEqual(db.execute_analytics_query(query, shop_id)[0]["value"], 77)
            self.assertEqual(db.execute_analytics_query(query, 1)[0]["value"], 37)
            db.update_khata("Ramesh", "4521", 9, "UDHAAR", shop_id=shop_id)
            db.customer_details(1, "Ramesh", "4521", details="Demo note")
            for note in ("Lane 4", "Deliver at noon"):
                decision = ai.Decision(intent="CUSTOMER_SAVE", customer_name="Ramesh", last4_digits="4521",
                                       details=note, detected_lang="en")
                ai.execute_decision(decision, "Ramesh 4521 save " + note, shop_id=shop_id)
            lookup = ai.Decision(intent="CUSTOMER_LOOKUP", customer_name="Ramesh", last4_digits="4521",
                                 detected_lang="en")
            with (patch.object(ai, "client") as groq, patch.object(ai, "call_groq_chat") as chat,
                  patch.object(ai, "generate_tts_base64", return_value="audio") as speech):
                groq.audio.transcriptions.create.return_value = {"text": "Ramesh 4521 details"}
                chat.return_value.choices = [SimpleNamespace(message=SimpleNamespace(content=lookup.model_dump_json()))]
                result = client.post("/api/voice-command", files={"audio": ("voice.wav", b"mock", "audio/wav")}).json()
                self.assertIn("Lane 4", result["reply_local"])
                self.assertIn("Deliver at noon", result["reply_local"])
                self.assertIn("₹9.00", result["reply_local"])
                speech.assert_called_once_with(result["reply_local"], "en")
                self.assertEqual(result["logs"][0]["action_type"], "CUSTOMER_LOOKUP")
            demo = db.customer_details(1, "Ramesh", "4521")
            self.assertEqual((demo["notes"], demo["balance"]), ("Demo note", 450))
            before = db.get_recent_logs(shop_id=shop_id)
            for intent in ("CUSTOMER_SAVE", "CUSTOMER_LOOKUP"):
                missing = ai.Decision(intent=intent, customer_name="Ramesh", details="Lane 4")
                ai.execute_decision(missing, "Ramesh Lane 4", shop_id=shop_id)
                self.assertEqual(missing.intent, "INCOMPLETE_INPUT")
            self.assertEqual(before, db.get_recent_logs(shop_id=shop_id))
            self.assertEqual(client.post("/api/auth/logout").status_code, 200)
            self.assertEqual(client.get("/api/inventory").status_code, 401)
            self.assertEqual(client.post("/api/auth/login", json=credentials).status_code, 200)

    def test_native_script_name_and_spoken_digits_match_existing_account(self):
        decision = ai.Decision(intent="KHATA_UPDATE", detected_lang="hi", khata=dict(
            mode="UDHAAR", customer_name="Ramesh", source_name="रमेश", last4_digits="4521",
            last4_words="चार पाँच दो एक", amount=35,
        ))
        result = ai.execute_decision(decision, "रमेश चार पाँच दो एक में ३५ रुपये उधार जोड़ो", shop_id=1)
        self.assertIn("485.00", result.grounded_reply)
        self.assertEqual(len(db.get_khata_ledger(1)), 3)

    def test_text_and_voice_endpoints_use_grounded_replies_and_audio(self):
        update = ai.Decision(intent="KHATA_UPDATE", detected_lang="en", khata=dict(
            mode="JAMA", customer_name="Ramesh", last4_digits="4521", amount=125))
        query = ai.Decision(intent="KHATA_QUERY", detected_lang="en", customer_name="Ramesh", last4_digits="4521")
        def completion(decision):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=decision.model_dump_json()))])

        with (TestClient(main.app) as client, patch.object(ai, "client") as groq,
              patch.object(ai, "call_groq_chat", side_effect=[completion(update), completion(query)]),
              patch.object(main, "generate_tts_base64", return_value="audio") as text_audio,
              patch.object(ai, "generate_tts_base64", return_value="voice") as voice_audio):
            session = client.post("/api/auth/login", json={"phone": "9876543210", "password": "1234"}).json()
            client.headers["Authorization"] = "Bearer " + session["token"]
            initial = client.get("/api/inventory").json()
            self.assertEqual(set(initial), {"inventory", "khata", "logs", "shop_name"})
            self.assertEqual(len(initial["khata"]), 3)
            self.assertEqual([r["action_type"] for r in initial["logs"]], ["WELCOME"])
            for endpoint in ("process-command", "voice-command"):
                invalid = client.post(f"/api/{endpoint}", json={})
                self.assertEqual(invalid.status_code, 422)
                self.assertEqual(invalid.json()["inventory"], initial["inventory"])
                self.assertEqual(invalid.json()["khata"], initial["khata"])
                self.assertEqual(invalid.json()["logs"], initial["logs"])
            command = "Ramesh 4521 paid 125 rupees"
            result = client.post("/api/process-command", json={"transcript": command}).json()
            self.assertEqual(result["logs"][0]["raw_command"], command)
            self.assertEqual(result["audio_base64"], "audio")
            self.assertIn("₹325.00", result["reply_local"])
            text_audio.assert_called_once_with(result["reply_local"], "en")
            groq.audio.transcriptions.create.return_value = {"text": "What does Ramesh 4521 owe?"}
            result = client.post("/api/voice-command", files={"audio": ("voice.wav", b"mock", "audio/wav")}).json()
            self.assertEqual(result["intent"], "KHATA_QUERY")
            self.assertIn("₹325.00", result["reply_local"])
            voice_audio.assert_called_once_with(result["reply_local"], "en")
            self.assertEqual(result["audio_base64"], "voice")
            self.assertEqual([r["action_type"] for r in result["logs"]], ["KHATA_QUERY", "JAMA", "WELCOME"])
            self.assertEqual(len(result["khata"]), 3)

    def test_customer_phone_schema_and_seed_data(self):
        ledger = db.get_khata_ledger(shop_id=1)
        self.assertEqual(len(ledger), 3)
        expected = {
            "Ramesh": ("4521", "9811124521"),
            "Suresh": ("8812", "9811128812"),
            "Meena": ("3094", "9811123094"),
        }
        for row in ledger:
            name = row["customer_name"]
            self.assertIn(name, expected)
            last4, phone = expected[name]
            self.assertEqual(row["last4_digits"], last4)
            self.assertEqual(row["customer_phone"], phone)
            self.assertEqual(phone[-4:], last4)

    def test_strict_onboarding_vs_fast_repeat_updates(self):
        # 1. Brand new customer on CUSTOMER_SAVE without 10-digit phone -> INCOMPLETE_INPUT
        new_save_fail = ai.Decision(
            intent="CUSTOMER_SAVE", customer_name="Aakash", last4_digits="7711",
            details="Gali 5", detected_lang="hi"
        )
        res = ai.execute_decision(new_save_fail, "Naya customer Aakash 7711 add karo Gali 5", shop_id=1)
        self.assertEqual(new_save_fail.intent, "INCOMPLETE_INPUT")
        self.assertIn("10-digit", res.grounded_reply)
        self.assertIn("poora", res.grounded_reply)
        self.assertIsNone(db.get_customer(1, "Aakash", "7711"))

        # 2. Brand new customer on CUSTOMER_SAVE with full 10-digit phone -> SUCCESS
        new_save_success = ai.Decision(
            intent="CUSTOMER_SAVE", customer_name="Aakash", phone_number="9822217711",
            details="Gali 5", detected_lang="hi"
        )
        res = ai.execute_decision(new_save_success, "Naya customer Aakash 9822217711 add karo Gali 5", shop_id=1)
        self.assertEqual(new_save_success.intent, "CUSTOMER_SAVE")
        cust = db.get_customer(1, "Aakash", "7711")
        self.assertIsNotNone(cust)
        self.assertEqual(cust["customer_phone"], "9822217711")
        self.assertEqual(cust["last4_digits"], "7711")
        self.assertEqual(cust["notes"], "Gali 5")

        # 3. Repeat updates for existing customer -> only Name + Last 4 needed!
        update = ai.Decision(
            intent="KHATA_UPDATE", detected_lang="hi",
            khata=dict(mode="UDHAAR", customer_name="Aakash", last4_digits="7711", amount=150)
        )
        res = ai.execute_decision(update, "Aakash 7711 ka 150 rupaye udhaar likho", shop_id=1)
        self.assertEqual(update.intent, "KHATA_UPDATE")
        self.assertIn("150.00", res.grounded_reply)
        cust = db.get_customer(1, "Aakash", "7711")
        self.assertEqual(cust["balance"], 150)
        self.assertEqual(cust["customer_phone"], "9822217711")

        # 4. Repeat lookup for existing customer -> only Name + Last 4 needed!
        lookup = ai.Decision(
            intent="CUSTOMER_LOOKUP", customer_name="Aakash", last4_digits="7711", detected_lang="en"
        )
        res = ai.execute_decision(lookup, "Aakash 7711 details", shop_id=1)
        self.assertEqual(lookup.intent, "CUSTOMER_LOOKUP")
        self.assertIn("Gali 5", res.grounded_reply)
        self.assertIn("150.00", res.grounded_reply)

        # 5. Brand new customer on KHATA_UPDATE without 10-digit phone -> INCOMPLETE_INPUT
        brand_new_khata_fail = ai.Decision(
            intent="KHATA_UPDATE", detected_lang="hi",
            khata=dict(mode="UDHAAR", customer_name="Pooja", last4_digits="6622", amount=200)
        )
        res = ai.execute_decision(brand_new_khata_fail, "Pooja 6622 ka 200 udhaar", shop_id=1)
        self.assertEqual(brand_new_khata_fail.intent, "INCOMPLETE_INPUT")
        self.assertIn("10-digit", res.grounded_reply)
        self.assertIsNone(db.get_customer(1, "Pooja", "6622"))

        # 6. Brand new customer on KHATA_UPDATE with 10-digit phone in transcript -> SUCCESS
        brand_new_khata_success = ai.Decision(
            intent="KHATA_UPDATE", detected_lang="hi", phone_number="9833316622",
            khata=dict(mode="UDHAAR", customer_name="Pooja", phone_number="9833316622", amount=200)
        )
        res = ai.execute_decision(brand_new_khata_success, "Pooja 9833316622 ka 200 udhaar", shop_id=1)
        self.assertEqual(brand_new_khata_success.intent, "KHATA_UPDATE")
        pooja = db.get_customer(1, "Pooja", "6622")
        self.assertIsNotNone(pooja)
        self.assertEqual(pooja["customer_phone"], "9833316622")
        self.assertEqual(pooja["last4_digits"], "6622")
        self.assertEqual(pooja["balance"], 200)

        # 7. Fast repeat payment for Pooja with only Name + Last 4
        payment = ai.Decision(
            intent="KHATA_UPDATE", detected_lang="hi",
            khata=dict(mode="JAMA", customer_name="Pooja", last4_digits="6622", amount=50)
        )
        res = ai.execute_decision(payment, "Pooja 6622 jama 50", shop_id=1)
        self.assertEqual(payment.intent, "KHATA_UPDATE")
        self.assertIn("150.00", res.grounded_reply)
        pooja = db.get_customer(1, "Pooja", "6622")
        self.assertEqual(pooja["balance"], 150)

    def test_delete_khata_customer_endpoint_and_isolation(self):
        # 1. Direct database helper test
        ledger_initial = db.get_khata_ledger(shop_id=1)
        self.assertEqual(len(ledger_initial), 3)
        target = ledger_initial[0]
        deleted = db.delete_khata_customer(shop_id=1, khata_id=target["id"])
        self.assertIsNotNone(deleted)
        self.assertEqual(deleted["customer_name"], target["customer_name"])
        self.assertEqual(deleted["last4_digits"], target["last4_digits"])
        self.assertEqual(deleted["balance"], target["balance"])
        self.assertEqual(len(db.get_khata_ledger(shop_id=1)), 2)

        # Non-existent customer returns None
        self.assertIsNone(db.delete_khata_customer(shop_id=1, khata_id=999999))
        self.assertIsNone(db.delete_khata_customer(shop_id=1, khata_id=target["id"]))

        # 2. Multi-tenant isolation for delete
        shop2_id = db.register_shop("9111111111", "Shop Two", "pass123")
        db.update_khata("Kavita", "9988", 300, "UDHAAR", customer_phone="9811119988", shop_id=shop2_id)
        cust_shop2 = db.get_khata_ledger(shop_id=shop2_id)[0]

        # Shop 1 cannot delete Shop 2's customer
        self.assertIsNone(db.delete_khata_customer(shop_id=1, khata_id=cust_shop2["id"]))
        self.assertEqual(len(db.get_khata_ledger(shop_id=shop2_id)), 1)

        # 3. HTTP DELETE endpoint test
        with TestClient(main.app) as client:
            # Unauthorized request returns 401
            unauth = client.delete(f"/api/khata/{cust_shop2['id']}")
            self.assertEqual(unauth.status_code, 401)

            # Login as Shop 2
            token2 = client.post("/api/auth/login", json={"phone": "9111111111", "password": "pass123"}).json()["token"]
            client.headers["Authorization"] = f"Bearer {token2}"

            # Trying to delete an invalid/shop 1 ID returns 404
            not_found = client.delete("/api/khata/999999")
            self.assertEqual(not_found.status_code, 404)

            # Successfully delete Shop 2's customer
            res = client.delete(f"/api/khata/{cust_shop2['id']}")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["status"], "ok")
            self.assertIn("Kavita", data["message"])
            self.assertEqual(len(data["khata"]), 0)
            self.assertEqual(data["logs"][0]["action_type"], "KHATA")
            self.assertIn("Removed customer Kavita - 9988 from khata", data["logs"][0]["summary"])
