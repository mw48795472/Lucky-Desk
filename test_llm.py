import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch

import agent_tools
import llm
import rag

BODY = dict(model=llm.MODEL, messages=[dict(role="user", content="q")])
LOCAL = dict(message=dict(role="assistant", content="local"), done=True, done_reason="stop")
CLOUD = ("a" * 32, "secret-token-value-123", "@cf/meta/llama-test")


class LlmTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (patch.object(llm, "LOCK", Path(tmp.name) / "ollama.lock"), patch.object(llm, "_fell_back", False)):
            p.start()
            self.addCleanup(p.stop)

    def cloud(self, **reply):
        for p in (patch.object(llm.cloud_ai, "settings", return_value=CLOUD),):
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(llm.cloud_ai, "chat", **reply)
        self.addCleanup(p.stop)
        return p.start()

    def test_local_only_without_cloud_settings(self):
        with patch.object(llm.cloud_ai, "settings", return_value=None), \
                patch.object(llm.cloud_ai, "chat") as cloud, patch.object(llm, "request", return_value=LOCAL) as local:
            self.assertEqual(llm.chat(BODY, 50), LOCAL)
            self.assertEqual(llm.describe(), dict(backend="local", label="qwen3:4b · 이 PC"))
        cloud.assert_not_called()
        local.assert_called_once_with("/api/chat", BODY, 50)

    def test_every_caller_falls_back_and_recovers(self):
        cloud = self.cloud(side_effect=ValueError("Workers AI HTTP 429"))
        with patch.object(llm, "request", return_value=LOCAL) as local, patch("builtins.print"):
            self.assertEqual(llm.describe()["backend"], "cloud")
            self.assertEqual(agent_tools.chat(BODY, 50)["content"], "local")
            self.assertEqual(rag.ollama("/api/chat", BODY)["message"]["content"], "local")
            self.assertEqual(local.call_count, 2)
            self.assertEqual(llm.describe()["backend"], "fallback")
            self.assertIn("qwen3:4b", llm.describe()["label"])
            cloud.side_effect, cloud.return_value = None, dict(content="cloud")
            self.assertEqual(agent_tools.chat(BODY, 50)["content"], "cloud")
            self.assertEqual(local.call_count, 2)
        self.assertEqual(llm.describe(), dict(backend="cloud", label="llama-test · Cloudflare"))
        self.assertNotIn(CLOUD[1], json.dumps(llm.describe()))

    def test_cloud_error_is_kept_when_there_is_no_local_model(self):
        self.cloud(side_effect=ValueError("Workers AI HTTP 401"))
        with patch.object(llm, "request", side_effect=ConnectionRefusedError), \
                self.assertRaisesRegex(ValueError, "HTTP 401"):
            llm.chat(BODY, 50)
        self.assertEqual(llm.describe()["backend"], "cloud")

    def test_no_retry_without_time_left(self):
        self.cloud(side_effect=TimeoutError("cloud"))
        with patch.object(llm, "request") as local, self.assertRaises(TimeoutError):
            llm.chat(BODY, llm.RETRY_SECONDS - 1)
        local.assert_not_called()

    def test_incomplete_local_answer_is_rejected(self):
        with patch.object(llm.cloud_ai, "settings", return_value=None), \
                patch.object(llm, "request", return_value=dict(LOCAL, done_reason="length")), \
                self.assertRaises(ValueError):
            agent_tools.chat(BODY, 50)

    def test_threads_take_turns(self):
        running, most = [], []

        def slow(*_):
            running.append(1)
            most.append(len(running))
            time.sleep(.05)
            running.pop()
            return LOCAL

        with patch.object(llm.cloud_ai, "settings", return_value=None), patch.object(llm, "request", slow):
            threads = [threading.Thread(target=llm.chat, args=(BODY, 10)) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(most, [1, 1, 1, 1])

    def test_another_process_is_waited_for_and_its_lock_dies_with_it(self):
        code = ("import sys,time,pathlib,llm; llm.LOCK=pathlib.Path(sys.argv[1])\n"
                "with llm._turn(5):\n print('held',flush=True); time.sleep(30)")
        child = subprocess.Popen([sys.executable, "-c", code, str(llm.LOCK)], stdout=subprocess.PIPE,
                                 cwd=Path(llm.__file__).parent)
        try:
            self.assertEqual(child.stdout.readline().strip(), b"held")
            with patch.object(llm.cloud_ai, "settings", return_value=None), \
                    patch.object(llm, "request", return_value=LOCAL) as local:
                with self.assertRaises(TimeoutError):
                    llm.chat(BODY, .5)
                local.assert_not_called()
                child.kill()
                child.wait()
                self.assertEqual(llm.chat(BODY, 5), LOCAL)
        finally:
            child.kill()
            child.wait()
            child.stdout.close()


if __name__ == "__main__":
    unittest.main()
