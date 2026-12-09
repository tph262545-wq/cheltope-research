"""Public-demo guards: optional server keys and in-memory research rate limits."""

import os
import unittest

from starlette.requests import Request

from backend.rate_limit import ResearchRateLimiter, client_ip, server_has_llm, server_has_tavily


def _request(headers: dict[str, str], host: str = "127.0.0.1") -> Request:
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/research",
        "raw_path": b"/research",
        "query_string": b"",
        "headers": [(name.lower().encode(), value.encode()) for name, value in headers.items()],
        "client": (host, 12345),
        "server": ("test", 80),
    }
    return Request(scope)


class RateLimiterTests(unittest.TestCase):
    def setUp(self):
        self._saved = {
            name: os.environ.get(name)
            for name in ("RATE_LIMIT_PER_IP_HOUR", "RATE_LIMIT_GLOBAL_DAY")
        }
        os.environ["RATE_LIMIT_PER_IP_HOUR"] = "3"
        os.environ["RATE_LIMIT_GLOBAL_DAY"] = "40"
        self.limiter = ResearchRateLimiter()

    def tearDown(self):
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def test_client_ip_prefers_cloudflare_then_forwarded_for(self):
        self.assertEqual(
            client_ip(_request({
                "CF-Connecting-IP": "203.0.113.8",
                "X-Forwarded-For": "198.51.100.4, 10.0.0.1",
            }, host="172.16.0.2")),
            "203.0.113.8",
        )
        self.assertEqual(
            client_ip(_request({"X-Forwarded-For": "198.51.100.4, 10.0.0.1"}, host="172.16.0.2")),
            "198.51.100.4",
        )
        self.assertEqual(client_ip(_request({}, host="172.16.0.2")), "172.16.0.2")

    def test_per_ip_hour_and_global_day(self):
        start = 1_700_000_000.0
        for _ in range(3):
            allowed, _message = self.limiter.allow("203.0.113.8", now=start)
            self.assertTrue(allowed)
        allowed, message = self.limiter.allow("203.0.113.8", now=start + 10)
        self.assertFalse(allowed)
        self.assertIn("per hour", message)

        allowed, _message = self.limiter.allow("203.0.113.9", now=start + 10)
        self.assertTrue(allowed)

        allowed, _message = self.limiter.allow("203.0.113.8", now=start + 3601)
        self.assertTrue(allowed)

        self.limiter.reset()
        os.environ["RATE_LIMIT_PER_IP_HOUR"] = "10"
        os.environ["RATE_LIMIT_GLOBAL_DAY"] = "2"
        self.assertTrue(self.limiter.allow("a", now=start)[0])
        self.assertTrue(self.limiter.allow("b", now=start)[0])
        allowed, message = self.limiter.allow("c", now=start + 1)
        self.assertFalse(allowed)
        self.assertIn("daily", message)
        # A day later the global window is open again.
        self.assertTrue(self.limiter.allow("c", now=start + 86401)[0])


class DemoApiTests(unittest.TestCase):
    def setUp(self):
        self._saved = {
            name: os.environ.get(name)
            for name in (
                "TAVILY_API_KEY",
                "OPENROUTER_API_KEY",
                "OPENAI_API_KEY",
                "RATE_LIMIT_PER_IP_HOUR",
                "RATE_LIMIT_GLOBAL_DAY",
            )
        }
        os.environ["RATE_LIMIT_PER_IP_HOUR"] = "3"
        os.environ["RATE_LIMIT_GLOBAL_DAY"] = "40"
        import application
        from backend.rate_limit import rate_limiter

        self.application = application
        self.rate_limiter = rate_limiter
        self._original_process = application.process_research
        rate_limiter.reset()

        async def _quiet(*_args, **_kwargs):
            return None

        application.process_research = _quiet
        from fastapi.testclient import TestClient

        self.client = TestClient(application.app)

    def tearDown(self):
        self.application.process_research = self._original_process
        self.rate_limiter.reset()
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def _ready_server(self):
        os.environ["TAVILY_API_KEY"] = "server-tavily-secret"
        os.environ["OPENROUTER_API_KEY"] = "server-llm-secret"
        os.environ.pop("OPENAI_API_KEY", None)

    def test_config_and_health_report_booleans_without_secrets(self):
        self._ready_server()
        config = self.client.get("/config")
        health = self.client.get("/health")
        self.assertEqual(config.status_code, 200)
        self.assertTrue(config.json()["server_tavily"])
        self.assertTrue(config.json()["server_llm"])
        self.assertTrue(health.json()["server_tavily"])
        self.assertTrue(health.json()["server_llm"])
        self.assertNotIn("server-tavily-secret", config.text + health.text)
        self.assertNotIn("server-llm-secret", config.text + health.text)
        self.assertTrue(server_has_tavily())
        self.assertTrue(server_has_llm())

        os.environ["TAVILY_API_KEY"] = "   "
        os.environ["OPENROUTER_API_KEY"] = ""
        self.assertFalse(self.client.get("/config").json()["server_tavily"])
        self.assertFalse(self.client.get("/health").json()["server_llm"])

    def test_research_uses_server_tavily_key_when_the_form_omits_one(self):
        self._ready_server()
        response = self.client.post(
            "/research",
            json={"company": "Ada", "report_template": "company"},
            headers={"CF-Connecting-IP": "203.0.113.20"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "accepted")
        self.assertNotIn("server-tavily-secret", response.text)

        os.environ["TAVILY_API_KEY"] = ""
        missing = self.client.post(
            "/research",
            json={"company": "Ada"},
            headers={"CF-Connecting-IP": "203.0.113.21"},
        )
        self.assertEqual(missing.status_code, 400)
        self.assertIn("Tavily", missing.json()["detail"])

        os.environ["TAVILY_API_KEY"] = "server-tavily-secret"
        os.environ["OPENROUTER_API_KEY"] = ""
        os.environ.pop("OPENAI_API_KEY", None)
        missing_llm = self.client.post(
            "/research",
            json={"company": "Ada"},
            headers={"CF-Connecting-IP": "203.0.113.22"},
        )
        self.assertEqual(missing_llm.status_code, 400)
        self.assertIn("OpenRouter", missing_llm.json()["detail"])

    def test_research_rate_limit_uses_cloudflare_ip(self):
        self._ready_server()
        os.environ["RATE_LIMIT_PER_IP_HOUR"] = "2"
        os.environ["RATE_LIMIT_GLOBAL_DAY"] = "40"
        headers = {
            "CF-Connecting-IP": "203.0.113.30",
            "X-Forwarded-For": "198.51.100.1",
        }
        for _ in range(2):
            response = self.client.post("/research", json={"company": "Ada"}, headers=headers)
            self.assertEqual(response.status_code, 200, response.text)
        limited = self.client.post("/research", json={"company": "Ada"}, headers=headers)
        self.assertEqual(limited.status_code, 429)
        self.assertIn("per hour", limited.json()["message"])
        self.assertEqual(limited.json()["detail"], limited.json()["message"])

        other = self.client.post(
            "/research",
            json={"company": "Ada"},
            headers={"CF-Connecting-IP": "203.0.113.31"},
        )
        self.assertEqual(other.status_code, 200)

        os.environ["RATE_LIMIT_GLOBAL_DAY"] = "1"
        os.environ["RATE_LIMIT_PER_IP_HOUR"] = "10"
        self.rate_limiter.reset()
        first = self.client.post(
            "/research",
            json={"company": "Ada"},
            headers={"CF-Connecting-IP": "203.0.113.40"},
        )
        self.assertEqual(first.status_code, 200)
        blocked = self.client.post(
            "/research",
            json={"company": "Ada"},
            headers={"CF-Connecting-IP": "203.0.113.41"},
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("daily", blocked.json()["message"])

    def test_unset_cors_allows_the_public_app_url(self):
        from application import _parse_cors_origins

        saved_cors = os.environ.pop("CORS_ORIGINS", None)
        saved_public = os.environ.get("PUBLIC_APP_URL")
        try:
            os.environ["PUBLIC_APP_URL"] = "https://research.cheltope.online/"
            self.assertEqual(_parse_cors_origins(), ["https://research.cheltope.online"])
            os.environ["CORS_ORIGINS"] = "*"
            self.assertEqual(_parse_cors_origins(), ["*"])
            os.environ["CORS_ORIGINS"] = "https://a.example, https://b.example/"
            self.assertEqual(_parse_cors_origins(), ["https://a.example", "https://b.example"])
        finally:
            if saved_cors is None:
                os.environ.pop("CORS_ORIGINS", None)
            else:
                os.environ["CORS_ORIGINS"] = saved_cors
            if saved_public is None:
                os.environ.pop("PUBLIC_APP_URL", None)
            else:
                os.environ["PUBLIC_APP_URL"] = saved_public


if __name__ == "__main__":
    unittest.main()
