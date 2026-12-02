import unittest

from .stream_protocol import StreamProtocolError, normalize_provider_event, parse_ndjson_lines, parse_sse_blocks


class StreamProtocolTests(unittest.TestCase):
    def test_sse_content_and_done_are_normalized(self):
        events = list(
            parse_sse_blocks(
                'id: a1\nevent: delta\ndata: {"content":"你好"}\n\n'
                'event: done\ndata: [DONE]\n\n'
            )
        )

        self.assertEqual([event["event_type"] for event in events], ["output.delta", "run.completed"])
        self.assertEqual(events[0]["payload"]["text"], "你好")
        self.assertEqual(events[0]["upstream"]["event_id"], "a1")

    def test_ndjson_openai_chunks_are_normalized(self):
        events = list(
            parse_ndjson_lines(
                '{"id":"chat-1","choices":[{"delta":{"content":"第一段"}}]}\n'
                '{"choices":[{"finish_reason":"stop"}]}\n'
            )
        )

        self.assertEqual([event["event_type"] for event in events], ["output.delta", "run.completed"])
        self.assertEqual(events[0]["payload"]["provider"], "openai_compatible")
        self.assertEqual(events[1]["payload"]["finish_reason"], "stop")

    def test_internal_event_preserves_structured_payload(self):
        event = normalize_provider_event("internal", {"event_type": "tool.call", "payload": {"tool": "lookup"}})

        self.assertEqual(event["event_type"], "tool.call")
        self.assertEqual(event["payload"], {"tool": "lookup"})

    def test_invalid_ndjson_reports_line_number(self):
        with self.assertRaisesRegex(StreamProtocolError, "第 2 行"):
            list(parse_ndjson_lines('{"ok":true}\nnot-json\n'))

