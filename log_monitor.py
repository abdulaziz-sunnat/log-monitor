"""
log-monitor: scan application logs and raise prioritised incidents.

Reads log lines like:
    2026-11-20 14:03:22 ERROR [payment-api] Timeout calling gateway after 5000ms

and checks them against rules in config.json:
  * error spikes:   too many ERROR lines from one service inside a time window
  * keyword alerts: known bad messages (timeouts, refused connections, ...)
  * silent service: a service that stopped logging (no heartbeat)
  * queue health:   message-queue metrics (depth, consumer lag, dead letters)
                    from lines like "Queue metrics topic=orders depth=120 lag=40 dlq=0"

Every incident links to a runbook in runbooks/ that says what to check,
how to fix it and when to escalate.

Each finding becomes an Incident with a priority (P1 = most urgent).
Standard library only, so it runs anywhere Python 3.10+ is installed.
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta

LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>DEBUG|INFO|WARN|WARNING|ERROR|CRITICAL)\s+"
    r"\[(?P<service>[\w.-]+)\]\s+"
    r"(?P<message>.*)$"
)
TS_FORMAT = "%Y-%m-%d %H:%M:%S"
PRIORITY_ORDER = {"P1": 1, "P2": 2, "P3": 3}
METRIC_RE = re.compile(r"\b(\w+)=([\w.-]+)")
RUNBOOK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runbooks")


@dataclass
class LogEntry:
    time: datetime
    level: str
    service: str
    message: str


@dataclass
class Incident:
    priority: str
    service: str
    rule: str
    first_seen: str
    count: int
    detail: str
    runbook: str = ""


def parse_line(line):
    """Turn one log line into a LogEntry, or None if it doesn't match the format."""
    match = LINE_RE.match(line.strip())
    if not match:
        return None
    level = match["level"].replace("WARNING", "WARN")
    return LogEntry(
        time=datetime.strptime(match["ts"], TS_FORMAT),
        level=level,
        service=match["service"],
        message=match["message"],
    )


def parse_lines(lines):
    """Parse many lines. Returns (entries, number_of_unparsed_lines)."""
    entries, skipped = [], 0
    for line in lines:
        if not line.strip():
            continue
        entry = parse_line(line)
        if entry is None:
            skipped += 1
        else:
            entries.append(entry)
    return entries, skipped


def check_error_spikes(entries, rule):
    """Flag a service once when it logs >= threshold errors within window_minutes."""
    window = timedelta(minutes=rule["window_minutes"])
    recent = defaultdict(deque)  # service -> times of recent errors
    flagged = {}
    for e in entries:
        if e.level not in ("ERROR", "CRITICAL"):
            continue
        q = recent[e.service]
        q.append(e.time)
        while q and e.time - q[0] > window:
            q.popleft()
        if len(q) >= rule["threshold"]:
            if e.service not in flagged:
                flagged[e.service] = Incident(
                    priority=rule["priority"],
                    service=e.service,
                    rule="error_spike",
                    first_seen=q[0].strftime(TS_FORMAT),
                    count=len(q),
                    detail=f"{len(q)} errors within {rule['window_minutes']} min",
                )
            else:
                flagged[e.service].count = max(flagged[e.service].count, len(q))
                flagged[e.service].detail = (
                    f"{flagged[e.service].count} errors within {rule['window_minutes']} min"
                )
    return list(flagged.values())


def check_keywords(entries, keyword_rules):
    """One incident per (service, keyword), counting every matching line."""
    found = {}
    for e in entries:
        for rule in keyword_rules:
            if re.search(rule["pattern"], e.message, re.IGNORECASE):
                key = (e.service, rule["name"])
                if key not in found:
                    found[key] = Incident(
                        priority=rule["priority"],
                        service=e.service,
                        rule=f"keyword:{rule['name']}",
                        first_seen=e.time.strftime(TS_FORMAT),
                        count=0,
                        detail=e.message,
                    )
                found[key].count += 1
    return list(found.values())


def check_silent_services(entries, rule, now=None):
    """Flag expected services whose last log line is older than max_silence_minutes."""
    if not entries:
        return []
    now = now or max(e.time for e in entries)
    last_seen = {}
    for e in entries:
        last_seen[e.service] = max(e.time, last_seen.get(e.service, e.time))
    limit = timedelta(minutes=rule["max_silence_minutes"])
    incidents = []
    for service in rule["expected_services"]:
        seen = last_seen.get(service)
        if seen is None:
            detail, first = "no log lines at all", now
        elif now - seen > limit:
            mins = int((now - seen).total_seconds() // 60)
            detail, first = f"silent for {mins} min", seen
        else:
            continue
        incidents.append(Incident(
            priority=rule["priority"],
            service=service,
            rule="silent_service",
            first_seen=first.strftime(TS_FORMAT),
            count=1,
            detail=detail,
        ))
    return incidents


def check_queues(entries, rule):
    """Check message-queue metrics per (service, topic).

    * each entry in rule["checks"] flags a metric that goes above its max
      (for example consumer lag above 500, or any message in the dead-letter queue)
    * rule["growing"] flags a metric that keeps rising for N samples in a row,
      which means consumers are falling behind even before a limit is hit
    """
    found, peak = {}, {}
    streak, run_start, last_value = {}, {}, {}
    growing = rule.get("growing")
    for e in entries:
        pairs = dict(METRIC_RE.findall(e.message))
        topic = pairs.get("topic")
        if not topic:
            continue
        for check in rule.get("checks", []):
            raw = pairs.get(check["field"], "")
            if not raw.isdigit() or int(raw) <= check["max"]:
                continue
            value, key = int(raw), (e.service, topic, check["name"])
            if key not in found:
                found[key] = Incident(
                    priority=check["priority"],
                    service=e.service,
                    rule=f"queue:{check['name']}",
                    first_seen=e.time.strftime(TS_FORMAT),
                    count=0,
                    detail="",
                )
                peak[key] = value
            found[key].count += 1
            peak[key] = max(peak[key], value)
            found[key].detail = (
                f"topic {topic}: {check['field']} peaked at {peak[key]} (limit {check['max']})"
            )
        if growing and pairs.get(growing["field"], "").isdigit():
            value, series = int(pairs[growing["field"]]), (e.service, topic)
            if series in last_value and value > last_value[series]:
                streak[series] += 1
            else:
                streak[series], run_start[series] = 1, (e.time, value)
            last_value[series] = value
            if streak[series] >= growing["samples"]:
                key = (e.service, topic, "lag_growing")
                start_time, start_value = run_start[series]
                found[key] = Incident(
                    priority=growing["priority"],
                    service=e.service,
                    rule="queue:lag_growing",
                    first_seen=start_time.strftime(TS_FORMAT),
                    count=max(streak[series], found[key].count if key in found else 0),
                    detail=(f"topic {topic}: {growing['field']} rose {streak[series]} samples "
                            f"in a row ({start_value} -> {value})"),
                )
    return list(found.values())


def attach_runbooks(incidents, runbook_dir=RUNBOOK_DIR):
    """Point each incident at runbooks/<rule>.md when that file exists."""
    for i in incidents:
        name = i.rule.replace(":", "-").replace("_", "-") + ".md"
        if os.path.exists(os.path.join(runbook_dir, name)):
            i.runbook = f"runbooks/{name}"
    return incidents


def analyse(entries, config, now=None):
    """Run every enabled rule and return incidents, most urgent first."""
    incidents = []
    if "error_spike" in config:
        incidents += check_error_spikes(entries, config["error_spike"])
    if "keywords" in config:
        incidents += check_keywords(entries, config["keywords"])
    if "silent_service" in config:
        incidents += check_silent_services(entries, config["silent_service"], now)
    if "queue_health" in config:
        incidents += check_queues(entries, config["queue_health"])
    attach_runbooks(incidents)
    incidents.sort(key=lambda i: (PRIORITY_ORDER.get(i.priority, 9), i.first_seen))
    return incidents


def service_summary(entries):
    """Count lines per service and level, for the summary table."""
    summary = defaultdict(lambda: defaultdict(int))
    for e in entries:
        summary[e.service][e.level] += 1
    return summary


def print_report(entries, skipped, incidents):
    print(f"Parsed {len(entries)} lines ({skipped} unrecognised)\n")
    print(f"{'SERVICE':<18}{'INFO':>6}{'WARN':>6}{'ERROR':>7}{'CRIT':>6}")
    for service, levels in sorted(service_summary(entries).items()):
        print(f"{service:<18}{levels['INFO']:>6}{levels['WARN']:>6}"
              f"{levels['ERROR']:>7}{levels['CRITICAL']:>6}")
    print()
    if not incidents:
        print("No incidents. All services healthy.")
        return
    print(f"{len(incidents)} incident(s):")
    for i in incidents:
        print(f"  [{i.priority}] {i.service:<16} {i.rule:<28} "
              f"x{i.count:<4} since {i.first_seen}  {i.detail}")
        if i.runbook:
            print(f"       runbook: {i.runbook}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Scan logs and raise prioritised incidents.")
    ap.add_argument("logfile", help="log file to scan, or - for stdin")
    ap.add_argument("-c", "--config", default="config.json", help="rules file (JSON)")
    ap.add_argument("--json", metavar="FILE", help="also write incidents to a JSON file")
    args = ap.parse_args(argv)

    with open(args.config, encoding="utf-8") as f:
        config = json.load(f)
    if args.logfile == "-":
        lines = sys.stdin.readlines()
    else:
        with open(args.logfile, encoding="utf-8") as f:
            lines = f.readlines()

    entries, skipped = parse_lines(lines)
    incidents = analyse(entries, config)
    print_report(entries, skipped, incidents)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump([asdict(i) for i in incidents], f, indent=2)

    # Exit code 2 when there is a P1, so scripts and CI jobs can react to it.
    return 2 if any(i.priority == "P1" for i in incidents) else 0


if __name__ == "__main__":
    sys.exit(main())
