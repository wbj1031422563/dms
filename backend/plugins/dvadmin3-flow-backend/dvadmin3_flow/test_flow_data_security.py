from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from rest_framework.test import APIClient

from business_flow.modules.office_supplies.models import OfficeSupplyRequisition
from dvadmin.system.models import Dept, Users

from .models import FlowData, FlowInfo, FlowRecord
from .views.flow_data import _can_view_flow


FLOW_BASE = "/api/dvadmin3_flow/flow_data"


class FlowDataSecurityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "flow-security-test"
        self.dept = Dept.objects.create(name="流程安全测试部", key="flow-security-dept")
        self.owner = Users.objects.create(
            username="flow-security-owner", name="流程发起人", dept=self.dept, is_active=True
        )
        self.reviewer = Users.objects.create(
            username="flow-security-reviewer", name="审批人", dept=self.dept, is_active=True
        )
        self.other = Users.objects.create(
            username="flow-security-other", name="无关用户", is_active=True
        )
        self.flow_info = FlowInfo.objects.create(
            name="流程安全测试",
            operation="create",
            status=1,
            content_type=ContentType.objects.get_for_model(OfficeSupplyRequisition),
        )

    def _flow(self):
        flow = FlowData.objects.create(
            flow_info=self.flow_info,
            name="流程安全测试单",
            models_name="office_supply_requisition",
            start_user=self.owner,
            creator=self.owner,
            current_node={"id": "approval", "name": "部门审批"},
            pre_change_content={"type": "create", "id": 999999, "update_fields": {"purpose": "测试"}},
        )
        return flow

    def test_flow_detail_is_hidden_from_unrelated_authenticated_user(self):
        flow = self._flow()
        self.client.force_authenticate(user=self.other)
        self.assertFalse(_can_view_flow(flow, self.other))

        response = self.client.get(f"{FLOW_BASE}/{flow.id}/get_pre_change_content/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 400)
        self.assertIsNone(response.data["data"])

    def test_flow_detail_is_visible_to_initiator(self):
        flow = self._flow()
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(f"{FLOW_BASE}/{flow.id}/get_pre_change_content/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("测试", response.data["data"]["form_data"].values())

    def test_approval_cannot_update_a_different_user_current_node(self):
        flow = self._flow()
        old_record = FlowRecord.objects.create(
            flow_data=flow,
            current_node_id="old-approval",
            type="Approval",
            status=1,
        )
        old_record.pre_user.set([self.reviewer])
        current_record = FlowRecord.objects.create(
            flow_data=flow,
            current_node_id="current-approval",
            type="Approval",
            status=0,
        )
        current_record.pre_user.set([self.other])
        self.client.force_authenticate(user=self.reviewer)

        response = self.client.post(
            f"{FLOW_BASE}/{flow.id}/handle_pass/",
            {"reason": "不应处理当前节点"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 400)
        current_record.refresh_from_db()
        self.assertEqual(current_record.status, 0)

