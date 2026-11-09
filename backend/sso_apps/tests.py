from unittest.mock import Mock

import requests
from django.test import SimpleTestCase, TestCase

from .models import SsoAppLink
from .serializers import SsoAppLinkCreateUpdateSerializer
from .health import normalize_health_url, probe_health_url


class SsoAppRegistrySerializerTests(TestCase):
    def payload(self, **overrides):
        data = {
            "name": "内部试验系统",
            "system_code": "test-system",
            "url": "https://system.example/",
            "access_mode": "internal",
            "iam_target_system_id": "internal:test-system",
            "release_state": "link",
            "verification_status": "unverified",
            "getticket_url": "https://system.example/api/ticket",
            "health_check_url": "https://system.example/healthz",
        }
        data.update(overrides)
        return data

    def test_registry_accepts_valid_internal_entry(self):
        serializer = SsoAppLinkCreateUpdateSerializer(data=self.payload())

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_registry_rejects_duplicate_or_invalid_system_code(self):
        SsoAppLink.objects.create(
            name="已存在系统",
            system_code="test-system",
            url="https://old.example/",
        )

        duplicate = SsoAppLinkCreateUpdateSerializer(data=self.payload())
        invalid = SsoAppLinkCreateUpdateSerializer(data=self.payload(system_code="bad code"))

        self.assertFalse(duplicate.is_valid())
        self.assertTrue(duplicate.errors)
        self.assertFalse(invalid.is_valid())
        self.assertTrue(invalid.errors)

    def test_registry_rejects_untrusted_metadata_urls(self):
        serializer = SsoAppLinkCreateUpdateSerializer(
            data=self.payload(health_check_url="javascript:alert(1)")
        )

        self.assertFalse(serializer.is_valid())
        self.assertTrue(serializer.errors)

    def test_registry_does_not_allow_oa_or_plain_link_to_claim_sso(self):
        serializer = SsoAppLinkCreateUpdateSerializer(
            data=self.payload(access_mode="oa", iam_target_system_id="", release_state="sso", verification_status="verified")
        )

        self.assertFalse(serializer.is_valid())
        self.assertTrue(serializer.errors)


class SsoAppHealthProbeTests(SimpleTestCase):
    def response(self, status_code):
        response = Mock()
        response.status_code = status_code
        return response

    def test_probe_uses_head_and_only_returns_low_sensitivity_summary(self):
        http = Mock()
        http.head.return_value = self.response(200)

        result = probe_health_url("https://system.example/healthz", http=http)

        self.assertEqual(result, {"status": "healthy", "message": "HTTP 200"})
        http.head.assert_called_once_with(
            "https://system.example/healthz",
            allow_redirects=False,
            timeout=(3, 5),
        )
        self.assertNotIn("response", result)

    def test_probe_falls_back_to_streaming_get_for_head_not_allowed(self):
        http = Mock()
        http.head.return_value = self.response(405)
        http.get.return_value = self.response(204)

        result = probe_health_url("https://system.example/healthz", http=http)

        self.assertEqual(result["status"], "healthy")
        http.get.assert_called_once_with(
            "https://system.example/healthz",
            headers={"Range": "bytes=0-0"},
            allow_redirects=False,
            stream=True,
            timeout=(3, 5),
        )

    def test_probe_hides_network_error_details(self):
        http = Mock()
        http.head.side_effect = requests.Timeout("secret host detail")

        result = probe_health_url("https://system.example/healthz", http=http)

        self.assertEqual(result, {"status": "unhealthy", "message": "请求失败或目标系统不可达"})
        self.assertNotIn("secret host detail", str(result))

    def test_probe_rejects_credentials_and_fragments(self):
        with self.assertRaises(ValueError):
            normalize_health_url("https://admin:secret@system.example/healthz")
        with self.assertRaises(ValueError):
            normalize_health_url("https://system.example/healthz#private")
