import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import ai_pipeline as ai, database as db, main


class FixedCommandsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        folder = Path(self.temp_dir.name)
        self.patch_data = patch.object(db, "DATA_DIR", folder)
        self.patch_db = patch.object(db, "DB_PATH", folder / "test_fixed.db")
        self.patch_data.start()
        self.patch_db.start()
        db.init_db()

    def tearDown(self):
        self.patch_db.stop()
        self.patch_data.stop()
        self.temp_dir.cleanup()

    def test_language_locked_strictly_to_hindi_and_english(self):
        self.assertEqual(ai.GTTS_LANG_MAP, {"hi": "hi", "en": "en"})
        self.assertEqual(set(ai.ACTION_VERBS), {"hi", "en"})
        self.assertEqual(set(ai.NEW_ITEM_PROMPTS), {"hi", "en"})
        self.assertEqual(set(ai.NEW_CUSTOMER_PHONE_PROMPTS), {"hi", "en"})
        for banned in ("tanglish", "kanglish", "Kannada", "Tamil", "Telugu", "Gujarati", "Bengali", "Marathi", "Malayalam", "Odia"):
            self.assertNotIn(banned, ai.SYSTEM_PROMPT)
        for code in ("ta", "te", "kn", "bn", "mr", "gu", "pa", "ml", "or", "ur", "tanglish", "kanglish"):
            self.assertEqual(ai.Decision(detected_lang=code, intent="NOISE_ERROR").detected_lang, "hi")
        self.assertEqual(ai.Decision(detected_lang="en", intent="NOISE_ERROR").detected_lang, "en")

    def test_title_case_item_normalization(self):
        cases = {
            "cheeni": "Sugar",
            "चीनी": "Sugar",
            "dahi": "Curd",
            "dhai": "Curd",
            "mattha": "Curd",
            "दही": "Curd",
            "मट्ठा": "Curd",
            "doodh": "Milk",
            "दूध": "Milk",
            "tel": "Oil",
            "तेल": "Oil",
            "chawal": "Rice",
            "चावल": "Rice",
            "namak": "Salt",
            "नमक": "Salt",
            "gud": "Jaggery",
            "गुड़": "Jaggery",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(ai.normalize_item_name(raw), expected)

    def test_fixed_stock_add_and_sell_deterministic_without_llm(self):
        with patch.object(ai, "client", None):
            # 1. English ADD
            res = ai.run_ai_pipeline("Add 10 kg Sugar", shop_id=1)
            self.assertEqual(res["detected_lang"], "en")
            self.assertEqual(res["intent"], "INVENTORY_UPDATE")
            sugar = next(r for r in res["inventory"] if r["item_name"] == "sugar")
            self.assertEqual(sugar["quantity"], 110.0)
            self.assertIn("Sugar (+10 kg)", res["reply_local"])

            # 2. Hinglish ADD with cheeni -> Sugar
            res = ai.run_ai_pipeline("10 kilo cheeni add karo", shop_id=1)
            self.assertEqual(res["detected_lang"], "hi")
            sugar = next(r for r in res["inventory"] if r["item_name"] == "sugar")
            self.assertEqual(sugar["quantity"], 120.0)
            self.assertIn("Sugar (+10 kg)", res["reply_local"])

            # 3. Hinglish ADD with dhai (Curd, NOT 2.5 fraction!)
            res = ai.run_ai_pipeline("10 packet dhai add karo", shop_id=1)
            self.assertEqual(res["detected_lang"], "hi")
            curd = next(r for r in res["inventory"] if r["item_name"] == "curd")
            self.assertEqual(curd["quantity"], 70.0)
            self.assertIn("Curd (+10 packets)", res["reply_local"])

            # 4. English SELL
            res = ai.run_ai_pipeline("Sell 2 L Milk", shop_id=1)
            self.assertEqual(res["detected_lang"], "en")
            milk = next(r for r in res["inventory"] if r["item_name"] == "milk")
            self.assertEqual(milk["quantity"], 58.0)
            self.assertEqual(milk["units_sold"], 52.0)
            self.assertIn("Milk (-2 L)", res["reply_local"])

            # 5. Hinglish SELL 500 gram cheeni bik gaya -> -0.5 kg Sugar
            res = ai.run_ai_pipeline("500 gram cheeni bik gaya", shop_id=1)
            self.assertEqual(res["detected_lang"], "hi")
            sugar = next(r for r in res["inventory"] if r["item_name"] == "sugar")
            self.assertEqual(sugar["quantity"], 119.5)
            self.assertEqual(sugar["units_sold"], 60.5)
            self.assertIn("Sugar (-0.5 kg)", res["reply_local"])

    def test_fixed_new_item_create_upsert_and_remove_item(self):
        shop2 = db.register_shop("9444444444", "Shop Two", "pass123")
        db.create_inventory_item(shop2, "jaggery", 20, "kg", 55)

        with patch.object(ai, "client", None):
            # 1. Create Jaggery in shop 1
            res = ai.run_ai_pipeline("New item Jaggery 50 kg price 60", shop_id=1)
            self.assertEqual(res["detected_lang"], "en")
            self.assertEqual(res["intent"], "INVENTORY_UPDATE")
            jaggery = next(r for r in res["inventory"] if r["item_name"] == "jaggery")
            self.assertEqual((jaggery["quantity"], jaggery["unit"], jaggery["price"]), (50.0, "kg", 60.0))
            self.assertIn("New item Jaggery", res["reply_local"])

            # 2. Upsert Jaggery in shop 1
            res_up = ai.run_ai_pipeline("New item Jaggery 10 kg price 65", shop_id=1)
            jaggery = next(r for r in res_up["inventory"] if r["item_name"] == "jaggery")
            self.assertEqual((jaggery["quantity"], jaggery["price"]), (60.0, 65.0))

            # 3. Hinglish New item Haldi -> Turmeric
            res_h = ai.run_ai_pipeline("Naya item Haldi 5 kilo rate 80", shop_id=1)
            self.assertEqual(res_h["detected_lang"], "hi")
            turmeric = next(r for r in res_h["inventory"] if r["item_name"] == "turmeric")
            self.assertEqual((turmeric["quantity"], turmeric["unit"], turmeric["price"]), (5.0, "kg", 80.0))
            self.assertIn("Turmeric", res_h["reply_local"])

            # 4. Remove item Jaggery from shop 1 (logs STOCK, leaves shop 2 untouched)
            res_del = ai.run_ai_pipeline("Remove item Jaggery", shop_id=1)
            self.assertEqual(res_del["detected_lang"], "en")
            self.assertEqual(res_del["intent"], "INVENTORY_REMOVE")
            self.assertFalse(any(r["item_name"] == "jaggery" for r in res_del["inventory"]))
            self.assertIn("Removed Jaggery from inventory", res_del["reply_local"])
            logs = db.get_recent_logs(shop_id=1)
            self.assertEqual(logs[0]["action_type"], "STOCK")
            self.assertIn("Removed item Jaggery", logs[0]["summary"])
            self.assertEqual(len(db.get_inventory(shop2)), 1)

            # 5. Hinglish remove item: haldi hatao
            res_del_hi = ai.run_ai_pipeline("haldi hatao", shop_id=1)
            self.assertEqual(res_del_hi["detected_lang"], "hi")
            self.assertEqual(res_del_hi["intent"], "INVENTORY_REMOVE")
            self.assertFalse(any(r["item_name"] == "turmeric" for r in res_del_hi["inventory"]))
            self.assertEqual(db.get_recent_logs(shop_id=1)[0]["action_type"], "STOCK")

            # 6. Removing non-existent item returns INCOMPLETE_INPUT without deleting
            res_missing = ai.run_ai_pipeline("Remove item Jaggery", shop_id=1)
            self.assertEqual(res_missing["intent"], "INCOMPLETE_INPUT")
            self.assertIn("not in the inventory", res_missing["reply_local"])

    def test_fixed_khata_udhaar_jama_and_remove_customer(self):
        shop2 = db.register_shop("9555555555", "Shop Two", "pass123")
        db.update_khata("Ramesh", "4521", 100, "UDHAAR", customer_phone="9811124521", shop_id=shop2)

        with patch.object(ai, "client", None):
            # 1. Onboard Vikram with 10-digit phone + udhaar 500
            res = ai.run_ai_pipeline("Vikram 9812345678 udhaar 500", shop_id=1)
            self.assertEqual(res["detected_lang"], "hi")
            self.assertEqual(res["intent"], "KHATA_UPDATE")
            vikram = db.get_customer(1, "Vikram", "5678")
            self.assertIsNotNone(vikram)
            self.assertEqual((vikram["customer_phone"], vikram["balance"]), ("9812345678", 500.0))
            self.assertEqual(db.get_recent_logs(shop_id=1)[0]["action_type"], "UDHAAR")

            # 2. Ramesh 4521 jama 200 (seeded balance 450 -> 250)
            res_jama = ai.run_ai_pipeline("Ramesh 4521 jama 200", shop_id=1)
            self.assertEqual(res_jama["intent"], "KHATA_UPDATE")
            self.assertEqual(db.get_customer(1, "Ramesh", "4521")["balance"], 250.0)
            self.assertEqual(db.get_recent_logs(shop_id=1)[0]["action_type"], "JAMA")

            # 3. Remove customer Ramesh 4521 (deletes from shop 1, logs KHATA, leaves shop 2 untouched)
            res_del = ai.run_ai_pipeline("Remove customer Ramesh 4521", shop_id=1)
            self.assertEqual(res_del["detected_lang"], "en")
            self.assertEqual(res_del["intent"], "CUSTOMER_REMOVE")
            self.assertIsNone(db.get_customer(1, "Ramesh", "4521"))
            self.assertIn("Removed customer Ramesh - 4521", res_del["reply_local"])
            self.assertEqual(db.get_recent_logs(shop_id=1)[0]["action_type"], "KHATA")
            self.assertIsNotNone(db.get_customer(shop2, "Ramesh", "4521"))

            # 4. Hinglish remove customer: Vikram 5678 hatao
            res_del_hi = ai.run_ai_pipeline("Vikram 5678 hatao", shop_id=1)
            self.assertEqual(res_del_hi["detected_lang"], "hi")
            self.assertEqual(res_del_hi["intent"], "CUSTOMER_REMOVE")
            self.assertIsNone(db.get_customer(1, "Vikram", "5678"))
            self.assertEqual(db.get_recent_logs(shop_id=1)[0]["action_type"], "KHATA")

    def test_api_process_command_executes_all_ui_cheatsheet_chips(self):
        with (TestClient(main.app) as client,
              patch.object(ai, "client", None),
              patch.object(main, "generate_tts_base64", return_value="audio")):
            token = client.post("/api/auth/login", json={"phone": "9876543210", "password": "1234"}).json()["token"]
            client.headers["Authorization"] = f"Bearer {token}"

            for cmd in (
                "Add 10 kg Sugar",
                "Sell 2 L Milk",
                "New item Jaggery 50 kg price 60",
                "Remove item Jaggery",
                "Vikram 9812345678 udhaar 500",
                "Ramesh 4521 jama 200",
                "Remove customer Ramesh 4521",
            ):
                with self.subTest(cmd=cmd):
                    resp = client.post("/api/process-command", json={"transcript": cmd})
                    self.assertEqual(resp.status_code, 200)
                    body = resp.json()
                    self.assertNotIn(body["intent"], {"NOISE_ERROR", "INCOMPLETE_INPUT"})

    def test_frontend_command_cheatsheet_chips(self):
        root = Path(__file__).resolve().parent.parent / "frontend"
        index_html = (root / "index.html").read_text(encoding="utf-8")
        khata_html = (root / "khata.html").read_text(encoding="utf-8")

        for chip in ("Add 10 kg Sugar", "Sell 2 L Milk", "New item Jaggery 50 kg price 60", "Remove item Jaggery"):
            self.assertIn(f'data-cmd="{chip}"', index_html)
        self.assertNotIn("Innaki highest profit entha item?", index_html)

        for chip in ("Vikram 9812345678 udhaar 500", "Ramesh 4521 jama 200", "Remove customer Ramesh 4521"):
            self.assertIn(f'data-cmd="{chip}"', khata_html)
        self.assertNotIn("Rahul 7890 ki detail nikalo", khata_html)

        self.assertEqual(index_html.count('autocomplete="username"'), 2)
        self.assertIn('autocomplete="current-password"', index_html)
        self.assertNotIn('autocomplete="one-time-code"', index_html)
        self.assertIn('autocomplete="organization"', index_html)
        self.assertIn('autocomplete="new-password"', index_html)
        self.assertNotIn('id="fillDemo"', index_html)
        self.assertNotIn("Fill Demo Store", index_html)

    def test_chat_models_and_extended_fast_path_variants(self):
        self.assertFalse(hasattr(ai, "OPENROUTER_API_KEY"))
        self.assertEqual(
            ai.CHAT_MODELS,
            ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"],
        )

        with patch.object(ai, "client", None):
            # 1. "add 50 kg sugar, price 50 rupees" (upsert existing item)
            res = ai.run_ai_pipeline("add 50 kg sugar, price 50 rupees", shop_id=1)
            sugar = next(r for r in res["inventory"] if r["item_name"] == "sugar")
            self.assertEqual((sugar["quantity"], sugar["price"]), (150.0, 50.0))

            # 2. "add 50 kg jaggery 60 rupees" (create new item without 'price' keyword)
            res2 = ai.run_ai_pipeline("add 50 kg jaggery 60 rupees", shop_id=1)
            jaggery = next(r for r in res2["inventory"] if r["item_name"] == "jaggery")
            self.assertEqual((jaggery["quantity"], jaggery["unit"], jaggery["price"]), (50.0, "kg", 60.0))

            # 3. "50 kg jaggery price 65 add karo" (Hinglish upsert)
            res3 = ai.run_ai_pipeline("50 kg jaggery price 65 add karo", shop_id=1)
            jaggery = next(r for r in res3["inventory"] if r["item_name"] == "jaggery")
            self.assertEqual((jaggery["quantity"], jaggery["price"]), (100.0, 65.0))

            # 4. Hindi Devanagari add + rate update
            res4 = ai.run_ai_pipeline("10 किलो चीनी जोड़ो", shop_id=1)
            sugar = next(r for r in res4["inventory"] if r["item_name"] == "sugar")
            self.assertEqual(sugar["quantity"], 160.0)

            res5 = ai.run_ai_pipeline("Cheeni rate 55 karo", shop_id=1)
            sugar = next(r for r in res5["inventory"] if r["item_name"] == "sugar")
            self.assertEqual(sugar["price"], 55.0)

            # 5. Hindi Devanagari Khata
            res6 = ai.run_ai_pipeline("विक्रम 9812345678 उधार 500", shop_id=1)
            self.assertEqual(res6["intent"], "KHATA_UPDATE")
            self.assertEqual(db.get_customer(1, "Vikram", "5678")["balance"], 500.0)

            res7 = ai.run_ai_pipeline("रमेश 4521 जमा 200", shop_id=1)
            self.assertEqual(res7["intent"], "KHATA_UPDATE")
            self.assertEqual(db.get_customer(1, "Ramesh", "4521")["balance"], 250.0)

    def test_llm_fallback_hydrates_top_level_and_transcript_without_trap(self):
        # Simulate LLM returning top-level fields and omitting items[0].price_per_unit
        decision = ai.Decision(
            detected_lang="en",
            intent="INVENTORY_UPDATE",
            action="CREATE_ITEM",
            item_name="Cardamom",
            quantity=2,
            unit="kg",
            price_per_unit=1200,
        )
        res = ai.execute_decision(decision, "please stock 2 kg cardamom at 1200 rupees", shop_id=1)
        self.assertEqual(decision.intent, "INVENTORY_UPDATE")
        self.assertNotIn("specify its quantity, unit and selling price", res.grounded_reply)
        inv = {r["item_name"]: r for r in db.read_inventory(1)}
        self.assertIn("cardamom", inv)
        self.assertEqual((inv["cardamom"]["quantity"], inv["cardamom"]["price"]), (2.0, 1200.0))

        # Simulate LLM putting ADD with missing price_per_unit on a transcript that HAS price
        decision2 = ai.Decision(
            detected_lang="en",
            intent="INVENTORY_UPDATE",
            items=[ai.CommandItem(action="ADD", item_name="Cashew", quantity=5, unit="kg")],
        )
        res2 = ai.execute_decision(decision2, "kindly add 5 kg cashew price 900 rupees", shop_id=1)
        self.assertEqual(decision2.intent, "INVENTORY_UPDATE")
        self.assertNotIn("specify its quantity, unit and selling price", res2.grounded_reply)
        inv = {r["item_name"]: r for r in db.read_inventory(1)}
        self.assertIn("cashew", inv)
        self.assertEqual((inv["cashew"]["quantity"], inv["cashew"]["price"]), (5.0, 900.0))

    def test_groq_reasoning_strip_and_fallback_chain(self):
        from types import SimpleNamespace

        messages = [{"role": "user", "content": "hi"}]
        bad_json = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="<think>oops</think>not json"))])
        qwen_think_json = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(
                content='<think>\nreasoning...\n</think>\n```json\n{"detected_lang":"en","intent":"NOISE_ERROR"}\n```'
            ))]
        )
        backup_json = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))])

        with patch.object(ai, "client") as groq_client, self.assertLogs("voxmetrics"):
            # Primary emits invalid JSON -> falls back to qwen/qwen3.8-27b which emits <think>+fence JSON
            groq_client.chat.completions.create.side_effect = [bad_json, qwen_think_json]
            res1 = ai.call_groq_chat(messages)
            self.assertEqual(res1.choices[0].message.content, '{"detected_lang":"en","intent":"NOISE_ERROR"}')
            self.assertEqual(
                [c.kwargs["model"] for c in groq_client.chat.completions.create.call_args_list],
                ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"],
            )

            # Timeout on primary + fallback 1 -> falls back to openai/gpt-oss-20b
            groq_client.chat.completions.create.reset_mock()
            groq_client.chat.completions.create.side_effect = [TimeoutError("t1"), TimeoutError("t2"), backup_json]
            res2 = ai.call_groq_chat(messages)
            self.assertEqual(res2.choices[0].message.content, '{"ok": true}')
            self.assertEqual(
                [c.kwargs["model"] for c in groq_client.chat.completions.create.call_args_list],
                ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"],
            )

    def test_hindi_subtraction_verbs_gatao_ghatao_and_multi_item(self):
        self.assertIn("घटाओ", ai.SYSTEM_PROMPT)
        self.assertIn("गटाओ", ai.SYSTEM_PROMPT)
        self.assertEqual(ai.normalize_hindi_phonetics("10 kg दही गटाओ"), "10 kg दही घटाओ")
        self.assertEqual(ai.normalize_hindi_numbers("5 kg चीनी घटा दो"), "5 kg चीनी घटा दो")

        with patch.object(ai, "client", None):
            # 1. Multi-item comma-separated subtraction with Whisper typo "गटाओ"
            res = ai.run_ai_pipeline("10 kg दही गटाओ, 20 kg चावल गटाओ, 10 kg चीनी गटाओ", shop_id=1)
            self.assertEqual(res["detected_lang"], "hi")
            self.assertEqual(res["intent"], "INVENTORY_UPDATE")
            inv = {r["item_name"]: r for r in res["inventory"]}
            self.assertEqual(inv["curd"]["quantity"], 50.0)   # 60 - 10
            self.assertEqual(inv["rice"]["quantity"], 60.0)   # 80 - 20
            self.assertEqual(inv["sugar"]["quantity"], 90.0)  # 100 - 10
            self.assertIn("Curd (-10 packets)", res["reply_local"])
            self.assertIn("Rice (-20 kg)", res["reply_local"])
            self.assertIn("Sugar (-10 kg)", res["reply_local"])

            # 2. All single-item Devanagari, Hinglish, and English subtraction variants deduct (never add)
            cases = [
                ("5 kg चीनी घटा दो", "sugar", 85.0),
                ("5 kg चीनी गटा दो", "sugar", 80.0),
                ("5 kg sugar ghatao", "sugar", 75.0),
                ("5 kg sugar gatao", "sugar", 70.0),
                ("5 kg sugar kam karo", "sugar", 65.0),
                ("5 L doodh nikalo", "milk", 55.0),
                ("deduct 5 kg sugar", "sugar", 60.0),
                ("subtract 5 L milk", "milk", 50.0),
                ("minus 10 packets salt", "salt", 60.0),
                ("reduce 5 kg rice", "rice", 55.0),
            ]
            for cmd, item_key, expected_qty in cases:
                with self.subTest(cmd=cmd):
                    r = ai.run_ai_pipeline(cmd, shop_id=1)
                    inv = {row["item_name"]: row for row in r["inventory"]}
                    self.assertEqual(inv[item_key]["quantity"], expected_qty)
                    self.assertIn("(-", r["reply_local"])

            # 3. Distinction: "Jaggery hatao" deletes row, while "ghatao" only deducts stock
            ai.run_ai_pipeline("New item Jaggery 50 kg price 60", shop_id=1)
            r_deduct = ai.run_ai_pipeline("10 kg Jaggery ghatao", shop_id=1)
            inv = {row["item_name"]: row for row in r_deduct["inventory"]}
            self.assertEqual(inv["jaggery"]["quantity"], 40.0)
            r_remove = ai.run_ai_pipeline("Jaggery hatao", shop_id=1)
            self.assertEqual(r_remove["intent"], "INVENTORY_REMOVE")
            self.assertFalse(any(row["item_name"] == "jaggery" for row in r_remove["inventory"]))

        # 4. Guard against LLM misclassifying "गटाओ" as ADD
        wrong_decision = ai.Decision(
            detected_lang="hi",
            intent="INVENTORY_UPDATE",
            items=[ai.CommandItem(action="ADD", item_name="Sugar", quantity=5.0, unit="kg", source_clause="5 kg चीनी गटाओ")],
        )
        res_guard = ai.execute_decision(wrong_decision, "5 kg चीनी गटाओ", shop_id=1)
        self.assertIn("Sugar (-5 kg)", res_guard.grounded_reply)
        self.assertEqual(next(r for r in db.read_inventory(1) if r["item_name"] == "sugar")["quantity"], 55.0)


if __name__ == "__main__":
    unittest.main()
