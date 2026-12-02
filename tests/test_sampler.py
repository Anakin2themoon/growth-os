import io
import os
import unittest
import urllib.error
from unittest import mock

from tools import ai_citation_sampler as sampler


class SamplerTests(unittest.TestCase):
    def test_account_error_stops_engine_without_polluting_records(self):
        calls = {"openai": 0, "gemini": 0}

        def quota(question, market, language):
            calls["openai"] += 1
            raise urllib.error.HTTPError("https://api.openai.com", 429, "quota", {},
                                         io.BytesIO(b'{"error": {"message": "no credits"}}'))

        def answer(question, market, language):
            calls["gemini"] += 1
            return "text", ["https://example.com/a"]

        def timeout(question, market, language):
            raise TimeoutError("slow")

        queue = [{"locale": "en", "answer_id": f"q{i}", "question": "Q", "target_url": "https://example.com"}
                 for i in range(3)]
        plan = [{"engine": "openai", "market": "KZ", "locales": ["en"]},
                {"engine": "gemini", "market": "VN", "locales": ["en"]},
                {"engine": "yandex", "market": "RU", "locales": ["en"]}]
        providers = {"openai": (quota, ("OPENAI_API_KEY",)), "gemini": (answer, ("GEMINI_API_KEY",)),
                     "yandex": (timeout, ("YANDEX_SEARCH_API_KEY",))}
        env = {"OPENAI_API_KEY": "x", "GEMINI_API_KEY": "x", "YANDEX_SEARCH_API_KEY": ""}
        with mock.patch.dict(sampler.PROVIDERS, providers), mock.patch.dict(os.environ, env):
            records, skipped, blocked = sampler.run(queue, plan, None, 3, 0)
        self.assertEqual(calls, {"openai": 1, "gemini": 3})  # stopped after the first quota error
        self.assertEqual(blocked, {"openai": "HTTP 429 no credits"})
        self.assertEqual(skipped, {"yandex"})
        self.assertEqual([r["status"] for r in records], ["answer"] * 3)

        env["YANDEX_SEARCH_API_KEY"] = "x"
        with mock.patch.dict(sampler.PROVIDERS, providers), mock.patch.dict(os.environ, env):
            records, _, _ = sampler.run(queue, plan[2:], None, 1, 0)
        self.assertEqual(records[0]["status"], "failed")  # timeouts stay visible as failed samples


if __name__ == "__main__":
    unittest.main()
