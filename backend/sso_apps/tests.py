from django.test import TestCase

from .models import SsoAppLink
from .serializers import SsoAppLinkCreateUpdateSerializer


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
