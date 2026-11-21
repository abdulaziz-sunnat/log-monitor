import json
import os
import unittest
from datetime import datetime

import log_monitor as lm

HERE = os.path.dirname(os.path.abspath(__file__))


def lines(*rows):
    return [f"2026-11-20 {r}" for r in rows]


class ParseTests(unittest.TestCase):
    def test_parses_valid_line(self):
        e = lm.parse_line("2026-11-20 08:05:12 ERROR [payment-api] Timeout after 5000ms")
        self.assertEqual(e.level, "ERROR")
        self.assertEqual(e.service, "payment-api")
        self.assertEqual(e.message, "Timeout after 5000ms")
        self.assertEqual(e.time, datetime(2026, 11, 20, 8, 5, 12))

    def test_warning_is_normalised_to_warn(self):
        e = lm.parse_line("2026-11-20 08:00:00 WARNING [svc] slow")
        self.assertEqual(e.level, "WARN")

    def test_bad_lines_are_counted_not_crashed(self):
        entries, skipped = lm.parse_lines(["garbage", "", "2026-11-20 08:00:00 INFO [a] ok"])
        self.assertEqual(len(entries), 1)
        self.assertEqual(skipped, 1)


class RuleTests(unittest.TestCase):
    spike_rule = {"threshold": 3, "window_minutes": 2, "priority": "P1"}

    def test_error_spike_inside_window(self):
        entries, _ = lm.parse_lines(lines(
            "08:00:00 ERROR [api] a", "08:00:30 ERROR [api] b", "08:01:00 ERROR [api] c"))
        incidents = lm.check_error_spikes(entries, self.spike_rule)
        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0].count, 3)

    def test_errors_spread_out_are_not_a_spike(self):
        entries, _ = lm.parse_lines(lines(
            "08:00:00 ERROR [api] a", "08:03:00 ERROR [api] b", "08:06:00 ERROR [api] c"))
        self.assertEqual(lm.check_error_spikes(entries, self.spike_rule), [])

    def test_keyword_counts_each_service_separately(self):
        rules = [{"name": "timeout", "pattern": "timed? ?out", "priority": "P2"}]
        entries, _ = lm.parse_lines(lines(
            "08:00:00 ERROR [a] Timeout", "08:00:01 ERROR [a] timed out", "08:00:02 WARN [b] timeout"))
        incidents = {i.service: i.count for i in lm.check_keywords(entries, rules)}
        self.assertEqual(incidents, {"a": 2, "b": 1})

    def test_silent_and_missing_services(self):
        rule = {"expected_services": ["a", "b", "c"], "max_silence_minutes": 10, "priority": "P2"}
        entries, _ = lm.parse_lines(lines("08:00:00 INFO [a] hi", "08:30:00 INFO [b] hi"))
        found = {i.service: i.detail for i in lm.check_silent_services(entries, rule)}
        self.assertEqual(found, {"a": "silent for 30 min", "c": "no log lines at all"})


class SampleLogTests(unittest.TestCase):
    def test_sample_log_end_to_end(self):
        with open(os.path.join(HERE, "config.json")) as f:
            config = json.load(f)
        with open(os.path.join(HERE, "sample.log")) as f:
            entries, skipped = lm.parse_lines(f.readlines())
        incidents = lm.analyse(entries, config)
        self.assertEqual(skipped, 1)
        self.assertEqual(incidents[0].priority, "P1")  # most urgent first
        rules = {(i.service, i.rule) for i in incidents}
        self.assertIn(("payment-api", "error_spike"), rules)
        self.assertIn(("baggage-svc", "keyword:connection_refused"), rules)
        self.assertIn(("boarding-gw", "silent_service"), rules)

    def test_exit_code_is_2_when_p1(self):
        code = lm.main([os.path.join(HERE, "sample.log"), "-c", os.path.join(HERE, "config.json")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
