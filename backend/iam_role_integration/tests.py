from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from dvadmin.system.models import Dept, Role

from .models import IAMDeptMapping, IAMRoleMapping


class IAMMappingApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "codex-test"
        user_model = get_user_model()
        self.admin = user_model.objects.create(
            username="iam-mapping-admin",
            name="IAM 映射管理员",
            is_superuser=True,
            is_staff=True,
            is_active=True,
        )
        self.admin.set_password("test-password")
        self.admin.save(update_fields=["password"])
        self.client.force_authenticate(self.admin)
        self.role = Role.objects.create(name="映射测试角色", key="iam_mapping_test_role")
        self.dept = Dept.objects.create(name="映射测试部门")

    def test_role_and_department_mapping_crud_returns_labels(self):
        role_response = self.client.post(
            "/api/iam/roles/mappings/role/",
            {
                "iam_role_code": "MAPPING_TEST_ROLE",
                "iam_role_name": "映射测试角色",
                "local_role": self.role.id,
                "auto_sync": True,
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(role_response.status_code, 200, role_response.data)
        self.assertEqual(role_response.data["data"]["local_role_name"], "映射测试角色")

        list_response = self.client.get("/api/iam/roles/mappings/role/?page=1&limit=20")
        self.assertEqual(list_response.status_code, 200, list_response.data)
        self.assertTrue(any(item["iam_role_code"] == "MAPPING_TEST_ROLE" for item in list_response.data["data"]))

        dept_response = self.client.post(
            "/api/iam/roles/mappings/dept/",
            {
                "iam_dept_code": "MAPPING_TEST_DEPT",
                "iam_dept_name": "映射测试部门",
                "local_dept": self.dept.id,
                "auto_sync": True,
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(dept_response.status_code, 200, dept_response.data)
        self.assertEqual(dept_response.data["data"]["local_dept_name"], "映射测试部门")

        mapping_id = role_response.data["data"]["id"]
        patch_response = self.client.put(
            f"/api/iam/roles/mappings/role/{mapping_id}/",
            {
                "iam_role_code": "MAPPING_TEST_ROLE",
                "iam_role_name": "映射测试角色",
                "local_role": self.role.id,
                "auto_sync": False,
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(patch_response.status_code, 200, patch_response.data)
        self.assertFalse(patch_response.data["data"]["auto_sync"])
