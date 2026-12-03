import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient

from .views import OA_CODE_TTL_SECONDS, OaSsoExchangeView


@override_settings(CACHES={
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "oa-sso-exchange-tests"},
})
class OaSsoExchangeTests(SimpleTestCase):
    def test_one_code_has_only_one_concurrent_winner(self):
        code = uuid.uuid4().hex
        cache.set(f"oa_sso_code:{code}", {"access": "mock-access", "refresh": "mock-refresh"}, OA_CODE_TTL_SECONDS)
        ready = Barrier(8)

        def redeem(_):
            ready.wait(timeout=5)
            return OaSsoExchangeView().post(SimpleNamespace(data={"code": code})).status_code

        with patch("oa_integration.views.Users") as users, patch(
            "oa_integration.views.AccessToken", return_value={"user_id": 1}
        ), patch("oa_integration.views.record_auth_audit"):
            users.objects.filter.return_value.first.return_value = SimpleNamespace(id=1, username="oa", name="OA")
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(redeem, range(8)))
        self.assertEqual(sorted(results), [200] + [401] * 7)
        users.objects.filter.assert_called_once_with(id=1, is_active=True)

    @patch("oa_integration.views.record_auth_audit")
    def test_malformed_and_missing_codes_return_client_errors(self, _audit):
        client = APIClient()
        for payload, status in (({"code": [1]}, 400), (["not-an-object"], 400), ({"code": "bad"}, 401)):
            with self.subTest(payload=payload):
                self.assertEqual(client.post("/api/oa/sso-exchange/", payload, format="json").status_code, status)

    @patch("oa_integration.views.record_auth_audit")
    @patch("oa_integration.views.consume_cached_credential", side_effect=RedisConnectionError)
    def test_unavailable_cache_returns_safe_retry_error(self, _consume, _audit):
        response = APIClient().post("/api/oa/sso-exchange/", {"code": uuid.uuid4().hex}, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["error_code"], "AUTH_UPSTREAM_UNAVAILABLE")
