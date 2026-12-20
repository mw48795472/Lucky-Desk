import json
import os
import unittest
from unittest import mock

import cloud_ai

ENV = dict(LUCKY_CF_ACCOUNT_ID="0123456789abcdef0123456789abcdef",
           LUCKY_CF_API_TOKEN="t" * 40)


class CloudAiTest(unittest.TestCase):
    def test_unconfigured_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(cloud_ai, "CONFIG", cloud_ai.Path("/nonexistent")):
            self.assertFalse(cloud_ai.configured())

    def test_rejects_malformed_account(self):
        with mock.patch.dict(os.environ, dict(ENV, LUCKY_CF_ACCOUNT_ID="nope"), clear=True):
            self.assertIsNone(cloud_ai.settings())

    def test_translates_ollama_body(self):
        schema = {"type": "object", "properties": {"ref": {"type": "integer", "enum": [1, 2]}}}
        body = cloud_ai.request_body(dict(
            model="qwen3:4b", format=schema, stream=False,
            messages=[dict(role="system", content="x /no_think"), dict(role="user", content="q\n/no_think")],
            options=dict(temperature=0, num_predict=32)))
        self.assertEqual(body["response_format"], {"type": "json_schema", "json_schema": schema})
        self.assertEqual([m["content"] for m in body["messages"]], ["x", "q"])
        self.assertEqual(body["max_tokens"], 64)
        self.assertNotIn("model", body)

    def test_reads_parsed_and_string_responses(self):
        self.assertEqual(json.loads(cloud_ai.message({"result": {"response": {"ref": 2}}, "success": True})["content"]),
                         {"ref": 2})
        self.assertEqual(cloud_ai.message({"result": {"response": '{"ref": 1}'}})["content"], '{"ref": 1}')
        with self.assertRaises(ValueError):
            cloud_ai.message({"success": False, "errors": [{"message": "JSON Mode couldn't be met"}]})

    def test_chat_routes_through_workers_ai(self):
        import agent_tools
        sent = {}

        class Reply:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return json.dumps({"result": {"response": {"focus": "form"}}, "success": True}).encode()

        def fake(req, timeout):
            sent.update(url=req.full_url, auth=req.headers["Authorization"])
            return Reply()

        with mock.patch.dict(os.environ, ENV, clear=True), mock.patch.object(cloud_ai, "urlopen", fake):
            msg = agent_tools.chat(dict(messages=[dict(role="user", content="q")], format={"type": "object"}), 30)
        self.assertEqual(json.loads(msg["content"]), {"focus": "form"})
        self.assertTrue(sent["url"].endswith("/accounts/" + ENV["LUCKY_CF_ACCOUNT_ID"] + "/ai/run/" + cloud_ai.DEFAULT_MODEL))
        self.assertEqual(sent["auth"], "Bearer " + ENV["LUCKY_CF_API_TOKEN"])


if __name__ == "__main__":
    unittest.main()
