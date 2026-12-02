import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

import psycopg

from server.main import app
from server.src.geolocation import visit_location
from server.src.visits import attribution


class VisitValidationTests(unittest.TestCase):
    def test_urls_are_reduced_and_unknown_fields_discarded(self):
        result = attribution({
            "landing_page": "/articles?email=private#section",
            "referrer": "https://EXAMPLE.com/private?token=secret",
            "utm_source": "linkedin", "unrecognized": "ignored",
        })
        self.assertEqual(result["landing_page"], "/articles")
        self.assertEqual(result["referrer_hostname"], "example.com")
        self.assertNotIn("unrecognized", result)
        self.assertNotIn("referrer", result)

    def test_invalid_requests_never_open_database(self):
        with patch("server.src.visits.connect_postgres") as connect:
            client = app.test_client()
            for data in [[], {"utm_source": []}, {"utm_campaign": "x" * 201},
                         {"landing_page": "https://example.com"},
                         {"referrer": "javascript:alert(1)"},
                         {"referrer": "https://bad host.example/path"}, {"utm_term": "\x00"}]:
                with self.subTest(data=data):
                    self.assertEqual(client.post("/api/visit", json=data).status_code, 400)
            self.assertEqual(client.post("/api/visit", data="{", content_type="application/json").status_code, 400)
            self.assertEqual(client.post("/api/visit", data="x" * 9000).status_code, 413)
            connect.assert_not_called()

    def test_database_outage_does_not_set_cookie(self):
        with patch("server.src.visits.connect_postgres", side_effect=psycopg.OperationalError):
            result = app.test_client().post("/api/visit", json={})
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("Set-Cookie", result.headers)

    def test_geoip_trust_and_unknown_addresses(self):
        reader = Mock()
        reader.get.return_value = {"country": {"iso_code": "US"}, "subdivisions": [{"iso_code": "IL", "names": {"en": "Illinois"}}]}
        with patch.dict(app.extensions, {"geoip": reader}):
            with patch.dict(os.environ, {"TRUST_VISITOR_PROXY": "1"}):
                with app.test_request_context(headers={"X-Visitor-IP": "8.8.8.8"}):
                    self.assertEqual(visit_location(), ("US", "IL", "Illinois"))
                reader.get.assert_called_once_with("8.8.8.8")
                reader.reset_mock()
                for ip in ["", "not-an-ip", "127.0.0.1", "10.0.0.1", "::1"]:
                    with app.test_request_context(headers={"X-Visitor-IP": ip}):
                        self.assertEqual(visit_location(), (None, None, None))
                reader.get.assert_not_called()
            with patch.dict(os.environ, {"TRUST_VISITOR_PROXY": "0"}):
                with app.test_request_context(headers={"X-Visitor-IP": "8.8.8.8"}):
                    self.assertEqual(visit_location(), (None, None, None))

    def test_geoip_provider_with_region_name_only(self):
        reader = Mock()
        reader.get.return_value = {"country": {"iso_code": "US"}, "subdivisions": [{"names": {"en": "California"}}]}
        with patch.dict(app.extensions, {"geoip": reader}):
            with app.test_request_context(environ_base={"REMOTE_ADDR": "8.8.8.8"}):
                with patch.dict(os.environ, {"TRUST_VISITOR_PROXY": "0"}):
                    self.assertEqual(visit_location(), ("US", None, "California"))


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "Requires a disposable Postgres database")
class VisitDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.url = os.environ["TEST_DATABASE_URL"]
        with psycopg.connect(cls.url, autocommit=True) as connection:
            database = connection.execute("SELECT current_database()").fetchone()[0]
            if not database.endswith("_test"):
                raise RuntimeError("TEST_DATABASE_URL database name must end in _test")
            for migration in sorted((Path(__file__).resolve().parents[2] / "neon/migrations").glob("*.sql")):
                connection.execute(migration.read_text())

    def setUp(self):
        self.environment = patch.dict(os.environ, {"DATABASE_URL": self.url, "K_SERVICE": "test-api"})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        with psycopg.connect(self.url) as connection:
            connection.execute(
                "TRUNCATE public.page_views, public.site_visitors, "
                "public.visit_sessions, public.contact_submissions"
            )

    def rows(self, query, args=()):
        with psycopg.connect(self.url) as connection:
            return connection.execute(query, args).fetchall()

    def test_cookie_session_reuse_and_immutable_attribution(self):
        client = app.test_client()
        with patch("server.src.visits.visit_location", return_value=("US", "IL", "Illinois")):
            first = client.post("/api/visit", json={
                "landing_page": "/articles?secret=value", "referrer": "https://linkedin.com/feed?q=private",
                "utm_source": "linkedin", "utm_medium": "social", "utm_campaign": "launch",
                "utm_term": "portfolio", "utm_content": "profile",
            })
        self.assertEqual(first.status_code, 204)
        cookie = first.headers["Set-Cookie"]
        for flag in ["HttpOnly", "Secure", "SameSite=Lax", "Max-Age=31536000"]:
            self.assertIn(flag, cookie)
        second = client.post("/api/visit", json={"landing_page": "/", "utm_source": "changed"})
        self.assertEqual(second.status_code, 204)
        self.assertNotIn("Set-Cookie", second.headers)
        self.assertEqual(self.rows("SELECT count(*) FROM public.site_visitors"), [(1,)])
        self.assertEqual(self.rows("""SELECT request_count, country_code, region_code, region_name, landing_page,
            referrer_hostname, utm_source, utm_medium, utm_campaign, utm_term, utm_content
            FROM public.visit_sessions"""),
            [(2, "US", "IL", "Illinois", "/articles", "linkedin.com", "linkedin", "social", "launch", "portfolio", "profile")])

    def test_expired_session_creates_new_session(self):
        client = app.test_client()
        self.assertEqual(client.post("/api/visit").status_code, 204)
        with psycopg.connect(self.url) as connection:
            connection.execute("""UPDATE public.visit_sessions
                SET started_at = now() - interval '1 hour', last_seen_at = now() - interval '31 minutes'""")
        self.assertEqual(client.post("/api/visit", json={"landing_page": "/articles"}).status_code, 204)
        self.assertEqual(self.rows("SELECT count(*) FROM public.visit_sessions"), [(2,)])
        self.assertEqual(self.rows("SELECT count(*) FROM public.site_visitors"), [(1,)])

    def test_concurrent_requests_share_one_session(self):
        visitor = str(uuid4())

        def visit(_):
            with app.test_client() as client:
                client.set_cookie("visitor_id", visitor)
                return client.post("/api/visit", json={"landing_page": "/"}).status_code

        with ThreadPoolExecutor(max_workers=8) as executor:
            self.assertEqual(list(executor.map(visit, range(16))), [204] * 16)
        self.assertEqual(self.rows("SELECT request_count FROM public.visit_sessions"), [(16,)])

    def test_invalid_cookie_is_replaced(self):
        client = app.test_client()
        client.set_cookie("visitor_id", "invalid")
        result = client.post("/api/visit")
        self.assertEqual(result.status_code, 204)
        self.assertIn("visitor_id=", result.headers["Set-Cookie"])


if __name__ == "__main__":
    unittest.main()
