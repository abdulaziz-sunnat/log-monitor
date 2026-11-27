"""
kafka_lag: sample real Kafka consumer lag and write it as log-monitor metric lines.

It calls Kafka's own command-line tools (the same ones a middleware support
engineer uses on shift), so it needs no Python packages:

    kafka-consumer-groups.sh --describe   -> lag per partition for a consumer group
    kafka-get-offsets.sh                  -> how many messages sit in the dead-letter topic

Each sample becomes one line that log_monitor.py understands:

    2026-11-27 14:02:10 WARN [baggage-svc] Queue metrics topic=bag-sortation depth=742 lag=742 dlq=3

In Kafka the messages still waiting for a consumer group are its lag, so
depth and lag carry the same number here.

Example:
    export KAFKA_HOME=~/kafka/kafka_2.13-4.3.2
    python3 kafka_lag.py --group baggage-svc --topic bag-sortation --samples 10 --interval 15 >> kafka.log
    python3 log_monitor.py kafka.log
"""

import argparse
import os
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime

TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def parse_group_describe(text):
    """Sum lag per topic from `kafka-consumer-groups.sh --describe` output.

    A partition with no committed offset yet shows '-' for CURRENT-OFFSET and LAG;
    then every message in it is still waiting, so its LOG-END-OFFSET counts as lag.
    """
    lag = defaultdict(int)
    header = None
    for line in text.splitlines():
        cols = line.split()
        if not cols:
            continue
        if cols[0] == "GROUP":
            header = {name: i for i, name in enumerate(cols)}
            continue
        if header is None or len(cols) < len(header) - 3:
            continue  # warnings such as "has no active members"
        try:
            topic = cols[header["TOPIC"]]
            raw_lag = cols[header["LAG"]]
            end = cols[header["LOG-END-OFFSET"]]
        except (KeyError, IndexError):
            continue
        if raw_lag.isdigit():
            lag[topic] += int(raw_lag)
        elif end.isdigit():
            lag[topic] += int(end)
    return dict(lag)


def parse_get_offsets(text):
    """Sum the end offsets from `kafka-get-offsets.sh` lines like 'topic:0:42'."""
    total = 0
    for line in text.splitlines():
        parts = line.strip().rsplit(":", 2)
        if len(parts) == 3 and parts[2].isdigit():
            total += int(parts[2])
    return total


def metric_line(when, service, topic, lag, dlq, warn_lag):
    level = "WARN" if lag >= warn_lag or dlq > 0 else "INFO"
    return (f"{when.strftime(TS_FORMAT)} {level} [{service}] Queue metrics "
            f"topic={topic} depth={lag} lag={lag} dlq={dlq}")


def run_tool(kafka_home, tool, args):
    cmd = [os.path.join(kafka_home, "bin", tool)] + args
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return result.stdout


def sample(opts):
    describe = run_tool(opts.kafka_home, "kafka-consumer-groups.sh",
                        ["--bootstrap-server", opts.bootstrap, "--describe", "--group", opts.group])
    lags = parse_group_describe(describe)
    topics = [opts.topic] if opts.topic else sorted(lags)
    lines = []
    for topic in topics:
        dlq_topic = topic + opts.dlq_suffix
        dlq = parse_get_offsets(run_tool(opts.kafka_home, "kafka-get-offsets.sh",
                                         ["--bootstrap-server", opts.bootstrap, "--topic", dlq_topic]))
        lines.append(metric_line(datetime.now(), opts.service or opts.group, topic,
                                 lags.get(topic, 0), dlq, opts.warn_lag))
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write Kafka consumer lag as log-monitor metric lines.")
    ap.add_argument("--bootstrap", default="localhost:9092", help="Kafka bootstrap server")
    ap.add_argument("--group", required=True, help="consumer group to watch")
    ap.add_argument("--topic", help="only this topic (default: every topic the group reads)")
    ap.add_argument("--service", help="service name in the log line (default: the group name)")
    ap.add_argument("--dlq-suffix", default=".dlq", help="dead-letter topic = topic + this suffix")
    ap.add_argument("--warn-lag", type=int, default=500, help="lag at which the line is WARN")
    ap.add_argument("--samples", type=int, default=1, help="how many samples to take")
    ap.add_argument("--interval", type=float, default=15, help="seconds between samples")
    ap.add_argument("--kafka-home", default=os.environ.get("KAFKA_HOME", ""),
                    help="Kafka install folder (or set KAFKA_HOME)")
    opts = ap.parse_args(argv)
    if not opts.kafka_home:
        ap.error("set --kafka-home or the KAFKA_HOME environment variable")

    for n in range(opts.samples):
        for line in sample(opts):
            print(line, flush=True)
        if n < opts.samples - 1:
            time.sleep(opts.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())
