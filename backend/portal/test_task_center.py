from django.test import TestCase
from rest_framework.test import APIClient

from dvadmin.system.models import Dept, Users
from dvadmin3_flow.models import FlowData, FlowInfo, FlowRecord

from .task_center import build_task_center, build_task_center_page


TASK_CENTER_URL = "/api/portal/task-center/"


class PortalTaskCenterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.dept = Dept.objects.create(name="研发部", key="task-center-research")
        self.employee = Users.objects.create(
            username="task-center-employee", name="研发员工", dept=self.dept, is_active=True
        )
        self.reviewer = Users.objects.create(
            username="task-center-reviewer", name="研发审批人", dept=self.dept, is_active=True
        )
        self.flow_info = FlowInfo.objects.create(name="耗材领用审批", operation="create", status=1)

    def _flow(self, *, start_user, status=0, assignee=None):
        flow = FlowData.objects.create(
            flow_info=self.flow_info,
            name=f"{start_user.name}发起的耗材领用审批",
            models_name="office_supply_requisition",
            status=status,
            start_user=start_user,
            creator=start_user,
            current_node={"id": "approval", "name": "部门审批"},
        )
        record = FlowRecord.objects.create(
            flow_data=flow,
            current_node_id="approval",
            type="Approval",
            status=0 if status == 0 else 1,
        )
        if assignee:
            record.pre_user.set([assignee])
        return flow

    def test_pending_is_scoped_to_assignee(self):
        visible = self._flow(start_user=self.employee, assignee=self.reviewer)
        self._flow(start_user=self.employee, assignee=self.employee)
        self.client.force_authenticate(user=self.reviewer)

        response = self.client.get(TASK_CENTER_URL, {"tab": "pending"})

        self.assertEqual(response.status_code, 200, response.data)
        data = response.data["data"]
        self.assertEqual(data["counts"]["pending"], 1)
        self.assertEqual([item["flow_id"] for item in data["items"]], [visible.id])
        self.assertTrue(data["items"][0]["can_handle"])
        self.assertEqual(data["items"][0]["target"]["path"], "/flowTodo")

    def test_initiated_includes_own_flow(self):
        flow = self._flow(start_user=self.employee, assignee=self.reviewer)
        self.client.force_authenticate(user=self.employee)

        data = self.client.get(TASK_CENTER_URL, {"tab": "initiated"}).data["data"]

        self.assertEqual(data["counts"]["initiated"], 1)
        self.assertEqual(data["items"][0]["flow_id"], flow.id)
        self.assertEqual(data["items"][0]["actor"]["name"], self.employee.name)

    def test_requires_login_and_rejects_invalid_tab(self):
        self.assertIn(self.client.get(TASK_CENTER_URL).status_code, (401, 403))
        self.client.force_authenticate(user=self.employee)
        self.assertEqual(self.client.get(TASK_CENTER_URL, {"tab": "unknown"}).status_code, 400)

    def test_build_payload_has_stable_counts(self):
        self.client.force_authenticate(user=self.employee)
        self.assertEqual(build_task_center(self.employee, "completed")["counts"], {
            "pending": 0,
            "initiated": 0,
            "completed": 0,
        })

    def test_page_pagination_reports_total_without_materializing_all_items(self):
        first = self._flow(start_user=self.employee, assignee=self.reviewer)
        second = self._flow(start_user=self.employee, assignee=self.reviewer)

        page = build_task_center_page(self.employee, "initiated", offset=1, limit=1)

        self.assertEqual(page["total"], 2)
        self.assertFalse(page["has_more"])
        self.assertEqual(len(page["items"]), 1)
        self.assertIn(page["items"][0]["flow_id"], {first.id, second.id})
