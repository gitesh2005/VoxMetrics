import base64
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import httpx
from groq import NotFoundError

from backend import ai_pipeline as pipeline, database


class RegionalPipelineTests(unittest.TestCase):
    def test_groq_fallback_preserves_khata_prompt_and_json_contract(self):
        messages = [{"role": "system", "content": pipeline.SYSTEM_PROMPT},
                    {"role": "user", "content": "Check the ledger"}]
        error = NotFoundError("model_not_found", body=None, response=httpx.Response(
            404, request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")))
        with patch.object(pipeline, "client") as client, self.assertLogs("voxmetrics"):
            create = client.chat.completions.create
            create.side_effect = [error, error, "completed"]
            self.assertEqual(pipeline.call_groq_chat(messages), "completed")
            for call, model in zip(
                create.call_args_list,
                ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"],
                strict=True,
            ):
                self.assertEqual(call.kwargs, dict(model=model, messages=messages, temperature=0.0,
                                                   response_format={"type": "json_object"}))
        for intent in ("KHATA_UPDATE", "KHATA_QUERY"):
            self.assertIn(intent, messages[0]["content"])

    def test_voice_routes_and_english_retry(self):
        for code, voice in {**pipeline.GTTS_LANG_MAP, "hinglish": "hi", "unlisted": "hi"}.items():
            with self.subTest(code=code), patch("gtts.gTTS") as tts:
                tts.return_value.write_to_fp.side_effect = lambda buf: buf.write(b"mp3")
                self.assertEqual(pipeline.generate_tts_base64("reply", code),
                                 base64.b64encode(b"mp3").decode())
                tts.assert_called_once_with(text="reply", lang=voice)

        with patch("gtts.gTTS") as tts, patch.object(pipeline.logger, "warning"):
            english = Mock()
            english.write_to_fp.side_effect = lambda buf: buf.write(b"ok")
            tts.side_effect = [ValueError("unsupported"), english]
            self.assertTrue(pipeline.generate_tts_base64("reply", "hi"))
            self.assertEqual([c.kwargs["lang"] for c in tts.call_args_list], ["hi", "en"])
            tts.side_effect = OSError("offline")
            self.assertEqual(pipeline.generate_tts_base64("reply", "hi"), "")

    def test_whisper_autodetection_and_noise_gate(self):
        with (patch.object(pipeline, "client") as groq,
              patch.object(pipeline, "run_ai_pipeline") as interpret,
              patch.object(pipeline, "read_inventory", return_value=[]),
              patch.object(pipeline, "generate_tts_base64", return_value="")):
            transcribe = groq.audio.transcriptions.create
            transcribe.return_value = {"text": "unclear", "segments": [{"no_speech_prob": .9}]}
            result = pipeline.process_voice_command(b"audio", "test.wav", "audio/wav", shop_id=1)
            self.assertEqual(result["intent"], "NOISE_ERROR")
            interpret.assert_not_called()
            transcribe.assert_called_once_with(
                model="whisper-large-v3", file=("test.wav", b"audio", "audio/wav"),
                response_format="verbose_json", temperature=0.0,
                prompt=pipeline.WHISPER_PROMPT,
            )

    def test_hindi_sale_uses_quoted_verb_and_localized_database_result(self):
        transcript = "ग्राहक को 2 किलो चीनी बेची है"
        decision = pipeline.Decision(
            detected_lang="hi", intent="INVENTORY_UPDATE",
            items=[pipeline.CommandItem(action="SELL", item_name="cheeni", quantity=2,
                                        source_name="चीनी", action_words="बेची है", source_clause=transcript)],
        )
        translated = "चीनी का स्टॉक अपडेट हुआ (-2 किलो)."
        def response(content):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

        with (patch.object(pipeline, "client"), patch.object(pipeline, "read_inventory", return_value=[]),
              patch.object(pipeline, "get_existing_items", return_value=["sugar"]),
              patch.object(pipeline, "call_groq_chat", side_effect=[
                  response(decision.model_dump_json()), response('{"reply_local":"' + translated + '"}')
              ]), patch.object(pipeline, "update_inventory_batch", return_value=[
                  SimpleNamespace(item_name="sugar", before=9, after=7, unit="kg")
              ]) as write):
            result = pipeline.run_ai_pipeline(transcript, shop_id=1)
            self.assertEqual(result["reply_local"], translated)
            self.assertEqual(result["detected_lang"], "hi")
            self.assertEqual(write.call_args.args[0], [pipeline.InventoryWrite("sugar", 2.0, "SELL", "kg")])

    def test_regional_creation_requires_quoted_action_and_distinct_amounts(self):
        clause = "5 किलो हल्दी 80 रुपये में रखो"
        item = pipeline.CommandItem(
            action="CREATE_ITEM", item_name="Turmeric", quantity=5, price_per_unit=80,
            unit="kg", source_name="हल्दी", action_words="रखो", source_clause=clause,
        )
        self.assertTrue(pipeline._creation_stated(item, clause))
        item.action_words = "missing verb"
        self.assertFalse(pipeline._creation_stated(item, clause))
        item.action_words = "रखो"
        item.price_per_unit = 5
        self.assertFalse(pipeline._creation_stated(item, clause))

    def test_language_locked_to_hindi_and_english_only(self):
        for code, route in {"en": "en", "english": "en", "hi": "hi", "hinglish": "hi",
                            "ta": "hi", "te": "hi", "kn": "hi", "mr": "hi",
                            "bn": "hi", "gu": "hi", "pa": "hi", "tanglish": "hi"}.items():
            with self.subTest(code=code):
                decision = pipeline.Decision(detected_lang=code, intent="NOISE_ERROR")
                self.assertEqual(decision.detected_lang, route)

    def test_normalize_hindi_phonetics(self):
        cases = [
            ("500 ग्राम चीनि बिग गयी", "500 ग्राम चीनी बिक गई"),
            ("10 किलो दूद बिग गया", "10 किलो दूध बिक गया"),
            ("2 पैकेट बिग गए", "2 पैकेट बिक गए"),
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(pipeline.normalize_hindi_phonetics(inp), expected)

    def test_mixed_sell_and_add_hindi_clauses(self):
        phrase = "500 ग्राम चीनी बिग गई, 10 किलो दही आई है और 5 लीटर दूद बिग गया"
        decision = pipeline.Decision(
            intent="INVENTORY_UPDATE", detected_lang="hi",
            items=[
                pipeline.CommandItem(action="SELL", item_name="sugar", quantity=0.5,
                                     source_name="चीनी", source_clause="500 ग्राम चीनी बिग गई"),
                pipeline.CommandItem(action="ADD", item_name="curd", quantity=10,
                                     source_name="दही", source_clause="10 किलो दही आई है"),
                pipeline.CommandItem(action="SELL", item_name="milk", quantity=5,
                                     source_name="दूद", source_clause="5 लीटर दूद बिग गया"),
            ]
        )
        existing = ["sugar", "curd", "milk", "rice", "tea", "lentils", "oil", "salt"]
        units = {"sugar": "kg", "curd": "packets", "milk": "L", "rice": "kg",
                 "tea": "packets", "lentils": "kg", "oil": "L", "salt": "packets"}
        with patch.object(pipeline, "update_inventory_batch") as write:
            write.return_value = [
                SimpleNamespace(item_name="sugar", before=100.0, after=99.5, unit="kg"),
                SimpleNamespace(item_name="curd", before=60.0, after=70.0, unit="packets"),
                SimpleNamespace(item_name="milk", before=60.0, after=55.0, unit="L"),
            ]
            res = pipeline.execute_decision(decision, phrase, existing, units, shop_id=1)
            self.assertEqual(decision.intent, "INVENTORY_UPDATE")
            self.assertNotIn("Jodna hai ya bechna hai", res.grounded_reply)
            self.assertNotIn("जोड़ना है या बेचना है", res.grounded_reply)
            self.assertIn("Sugar", res.grounded_reply)
            self.assertIn("Curd", res.grounded_reply)
            self.assertIn("Milk", res.grounded_reply)
            self.assertEqual(len(write.call_args.args[0]), 3)
            self.assertEqual(write.call_args.args[0][0], pipeline.InventoryWrite("sugar", 0.5, "SELL", "kg", None))
            self.assertEqual(write.call_args.args[0][1], pipeline.InventoryWrite("curd", 10.0, "ADD", "packets", None))
            self.assertEqual(write.call_args.args[0][2], pipeline.InventoryWrite("milk", 5.0, "SELL", "L", None))

        decision_inferred = pipeline.Decision(
            intent="INVENTORY_UPDATE", detected_lang="hi",
            items=[
                pipeline.CommandItem(action="SELL", item_name="sugar", quantity=0.5),
                pipeline.CommandItem(action="ADD", item_name="curd", quantity=10),
                pipeline.CommandItem(action="SELL", item_name="milk", quantity=5),
            ]
        )
        with patch.object(pipeline, "update_inventory_batch") as write:
            write.return_value = [
                SimpleNamespace(item_name="sugar", before=100.0, after=99.5, unit="kg"),
                SimpleNamespace(item_name="curd", before=60.0, after=70.0, unit="packets"),
                SimpleNamespace(item_name="milk", before=60.0, after=55.0, unit="L"),
            ]
            res2 = pipeline.execute_decision(decision_inferred, phrase, existing, units, shop_id=1)
            self.assertEqual(decision_inferred.intent, "INVENTORY_UPDATE")
            self.assertNotIn("Jodna hai ya bechna hai", res2.grounded_reply)
            self.assertEqual(len(write.call_args.args[0]), 3)

    def test_normalize_hindi_numbers(self):
        cases = [
            ("डेढ़ सौ किलो गुड़", "150 kg गुड़"),
            ("ढाई सौ ग्राम", "250 ग्राम"),
            ("दो सौ पैकेट", "200 packets"),
            ("5 हज़ार रुपये", "5000 rupees"),
            ("सौ किलो और पचास रुपे", "100 kg और 50 rupees"),
            ("2 पैकेट दही डाल दो", "2 packets दही डाल दो"),
            ("cheeni ka rate 50 kar do", "cheeni ka rate 50 kar do"),
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(pipeline.normalize_hindi_numbers(inp), expected)

    def test_devanagari_hinglish_create_item_gud(self):
        phrase = "एड आइटम इन स्टॉक, आइटम नेम गुड, क्वांटिटी सौ किलो और प्रती किलो सेलिंग प्राइस इस पचास रुपे"
        item = pipeline.CommandItem(
            action="CREATE_ITEM",
            item_name="Jaggery (Gud)",
            quantity=100.0,
            unit="kg",
            price_per_unit=50.0,
            source_name="गुड",
            source_clause=phrase,
            action_words="एड",
        )
        self.assertTrue(pipeline._creation_stated(item, phrase))

        decision = pipeline.Decision(
            intent="INVENTORY_UPDATE",
            detected_lang="hi",
            items=[item],
        )
        with patch.object(pipeline, "update_inventory_batch") as write:
            write.return_value = [
                pipeline.ProductChange(item_name="jaggery", before=0.0, after=100.0, unit="kg", price=50.0, created=True),
            ]
            res = pipeline.execute_decision(decision, phrase, existing_items=["sugar", "milk"], shop_id=1)
            self.assertEqual(decision.intent, "INVENTORY_UPDATE")
            self.assertNotIn("Naya item add karne ke liye", res.grounded_reply)
            self.assertIn("Jaggery", res.grounded_reply)
            self.assertIn("100 kg", res.grounded_reply)
            self.assertIn("₹50/kg", res.grounded_reply)
            self.assertEqual(len(write.call_args.args[0]), 1)
            self.assertEqual(write.call_args.args[0][0], pipeline.InventoryWrite("jaggery", 100.0, "CREATE_ITEM", "kg", 50.0))

    def test_unseeded_regional_grocery_items_without_aliases(self):
        # Verify unseeded items are not in ITEM_ALIASES
        for unseeded in ["cumin", "semolina", "coriander", "toothpaste", "flattened_rice"]:
            self.assertNotIn(unseeded, pipeline.ITEM_ALIASES)

        with tempfile.TemporaryDirectory() as folder:
            database.DATA_DIR = Path(folder)
            database.DB_PATH = Path(folder) / "test_unseeded.db"
            database.initialize_database()

            # 1. CREATE_ITEM for unseeded item 'Cumin' translated from Hindi 'जीरा'
            phrase = "10 किलो जीरा 80 रुपे में ऐड करो"
            item = pipeline.CommandItem(
                action="CREATE_ITEM",
                item_name="Cumin",
                quantity=10.0,
                unit="kg",
                price_per_unit=80.0,
                source_name="जीरा",
                source_clause=phrase,
                action_words="ऐड करो",
            )
            self.assertTrue(pipeline._creation_stated(item, phrase))
            decision = pipeline.Decision(intent="INVENTORY_UPDATE", detected_lang="hi", items=[item])
            res = pipeline.execute_decision(decision, phrase, shop_id=1)
            self.assertEqual(decision.intent, "INVENTORY_UPDATE")
            self.assertIn("Cumin", res.grounded_reply)
            self.assertIn("10 kg @ ₹80/kg", res.grounded_reply)

            inv = {r["item_name"]: r for r in database.read_inventory(1)}
            self.assertIn("cumin", inv)
            self.assertEqual(inv["cumin"]["quantity"], 10.0)
            self.assertEqual(inv["cumin"]["price"], 80.0)

            # 2. CREATE_ITEM for multi-word unseeded item 'Flattened Rice' without source_name
            phrase2 = "add 20 packets flattened rice at 45 rupees"
            item2 = pipeline.CommandItem(
                action="CREATE_ITEM",
                item_name="Flattened Rice",
                quantity=20.0,
                unit="packets",
                price_per_unit=45.0,
                source_clause=phrase2,
                action_words="add",
            )
            self.assertTrue(pipeline._creation_stated(item2, phrase2))
            decision2 = pipeline.Decision(intent="INVENTORY_UPDATE", detected_lang="en", items=[item2])
            res2 = pipeline.execute_decision(decision2, phrase2, shop_id=1)
            self.assertIn("Flattened Rice", res2.grounded_reply)
            self.assertIn("+20 packets @ ₹45/packets", res2.grounded_reply)

            inv = {r["item_name"]: r for r in database.read_inventory(1)}
            self.assertIn("flattened_rice", inv)
            self.assertEqual(inv["flattened_rice"]["quantity"], 20.0)
            self.assertEqual(inv["flattened_rice"]["price"], 45.0)

            # 3. Subsequent SELL of the created unseeded item
            sell_phrase = "5 kg cumin sold"
            sell_item = pipeline.CommandItem(action="SELL", item_name="Cumin", quantity=5.0, unit="kg", source_clause=sell_phrase)
            decision3 = pipeline.Decision(intent="INVENTORY_UPDATE", detected_lang="en", items=[sell_item])
            res3 = pipeline.execute_decision(decision3, sell_phrase, shop_id=1)
            self.assertIn("Cumin (-5 kg)", res3.grounded_reply)
            inv = {r["item_name"]: r for r in database.read_inventory(1)}
            self.assertEqual(inv["cumin"]["quantity"], 5.0)
            self.assertEqual(inv["cumin"]["units_sold"], 5.0)
