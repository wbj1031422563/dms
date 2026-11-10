"""公共分页契约：空/越界页总数与恶意页码稳定性。"""
from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from dvadmin.utils.pagination import CustomPagination


class PaginationTests(SimpleTestCase):
    def paginate(self, query=None, data=None):
        request = Request(APIRequestFactory().get("/api/list/", query or {}))
        pager = CustomPagination()
        rows = pager.paginate_queryset(list(range(21)) if data is None else data, request)
        if pager.page is None:
            self.assertFalse(pager.display_page_controls)
        return pager.get_paginated_response(rows).data

    def test_page_metadata_and_existing_shape(self):
        result = self.paginate({"page": 2, "limit": 10})
        self.assertEqual(result["data"], list(range(10, 20)))
        self.assertEqual((result["code"], result["page"], result["limit"], result["total"]), (2000, 2, 10, 21))
        self.assertTrue(result["is_next"])
        self.assertTrue(result["is_previous"])

    def test_out_of_range_keeps_real_total(self):
        result = self.paginate({"page": 3, "limit": 10}, list(range(20)))
        self.assertEqual(result["data"], [])
        self.assertEqual((result["page"], result["total"]), (3, 20))
        self.assertTrue(result["is_previous"])
        self.assertFalse(result["is_next"])

    def test_empty_result(self):
        result = self.paginate({"page": 1}, [])
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["data"], [])
        self.assertFalse(result["is_previous"])
        self.assertFalse(result["is_next"])

    def test_last_and_blank_page(self):
        self.assertEqual(self.paginate({"page": "last"})["data"], [20])
        self.assertEqual(self.paginate({"page": ""})["page"], 1)

    def test_invalid_page_is_validation_error(self):
        for value in ("abc", "0", "-1", "1.5", "1e3", "9" * 5000):
            with self.subTest(page=value[:20]), self.assertRaises(ValidationError):
                self.paginate({"page": value})

    def test_limit_cap_and_legacy_fallback(self):
        self.assertEqual(self.paginate({"limit": 10000})["limit"], 999)
        self.assertEqual(self.paginate({"limit": "bad"})["limit"], 10)
