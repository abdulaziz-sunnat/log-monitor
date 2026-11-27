import unittest
from datetime import datetime

import kafka_lag as kl
import log_monitor as lm

DESCRIBE = """
Consumer group 'baggage-svc' has no active members.

GROUP           TOPIC           PARTITION  CURRENT-OFFSET  LOG-END-OFFSET  LAG             CONSUMER-ID     HOST            CLIENT-ID
baggage-svc     bag-sortation   0          120             400             280             -               -               -
baggage-svc     bag-sortation   1          100             350             250             -               -               -
baggage-svc     bag-sortation   2          -               90              -               -               -               -
baggage-svc     other-topic     0          5               5               0               -               -               -
"""


class KafkaLagTests(unittest.TestCase):
    def test_lag_is_summed_per_topic(self):
        self.assertEqual(kl.parse_group_describe(DESCRIBE),
                         {"bag-sortation": 280 + 250 + 90, "other-topic": 0})

    def test_unknown_text_gives_no_lag(self):
        self.assertEqual(kl.parse_group_describe("Error: group not found"), {})

    def test_dead_letter_offsets_are_summed(self):
        self.assertEqual(kl.parse_get_offsets("bag-sortation.dlq:0:2\nbag-sortation.dlq:1:1\n"), 3)

    def test_metric_line_is_read_by_log_monitor(self):
        line = kl.metric_line(datetime(2026, 11, 27, 14, 0, 0), "baggage-svc",
                              "bag-sortation", 620, 3, warn_lag=500)
        entry = lm.parse_line(line)
        self.assertEqual(entry.level, "WARN")
        rule = {"checks": [{"name": "dead_letters", "field": "dlq", "max": 0, "priority": "P1"}]}
        incidents = lm.check_queues([entry], rule)
        self.assertEqual(incidents[0].rule, "queue:dead_letters")

    def test_healthy_line_is_info(self):
        line = kl.metric_line(datetime(2026, 11, 27), "svc", "t", 10, 0, warn_lag=500)
        self.assertIn(" INFO [svc] ", line)


if __name__ == "__main__":
    unittest.main()
