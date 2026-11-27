# log-monitor

[![tests](https://github.com/abdulaziz-sunnat/log-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/abdulaziz-sunnat/log-monitor/actions/workflows/tests.yml)

A small Python tool that reads application logs and turns them into **prioritised incidents** (P1–P3), the way an IT operations or support team triages alerts.

I built it after a year in airport operations, where one slow payment gateway or a dropped baggage broker meant queues at every counter. The sample data imitates that kind of system (check-in, baggage, boarding, payments, and a message broker between them). All of it is made up.

![log-monitor output on the sample log](assets/demo-output.svg)

## What it detects

| Rule | What it means | Example |
|---|---|---|
| **Error spike** | A service logs too many errors in a short window | 5 payment errors in 5 minutes → **P1** |
| **Keyword alerts** | Known bad messages, matched with regex | `Connection refused` → **P1**, `Timeout` → **P2** |
| **Silent service** | A service that should be logging has gone quiet | No heartbeat from `boarding-gw` for 10+ min → **P2** |
| **Queue depth** | Too many messages waiting in a topic | `depth=1400` on `bag-sortation` (limit 1000) → **P2** |
| **Consumer lag** | Consumers are reading too far behind | `lag=1100` (limit 500) → **P2** |
| **Lag growing** | Lag keeps rising, sample after sample: an early warning | lag 40 → 310 → 620 → 1100 → **P2** |
| **Dead letters** | Messages that failed and were moved aside | any `dlq` above 0 → **P1** |

Queue rules read metric lines like the ones a Kafka or TIBCO EMS monitoring job writes:

```
2026-11-20 08:09:00 WARN [baggage-svc] Queue metrics topic=bag-sortation depth=1400 lag=1100 dlq=2
```

All thresholds, patterns and priorities live in [`config.json`](config.json), so you can tune them without touching the code.

## Run it

Needs Python 3.10+ and no other packages (tested on 3.10, 3.12 and 3.13).

```bash
python3 log_monitor.py sample.log
```

```
Parsed 32 lines (1 unrecognised)

SERVICE             INFO  WARN  ERROR  CRIT
baggage-svc            7     3      0     1
boarding-gw            3     0      0     0
checkin-api            9     0      1     0
payment-api            2     1      5     0

10 incident(s):
  [P1] payment-api      error_spike                  x5    since 2026-11-20 08:05:12  5 errors within 5 min
       runbook: runbooks/error-spike.md
  [P1] baggage-svc      queue:dead_letters           x2    since 2026-11-20 08:09:00  topic bag-sortation: dlq peaked at 2 (limit 0)
       runbook: runbooks/queue-dead-letters.md
  [P1] baggage-svc      keyword:connection_refused   x1    since 2026-11-20 08:11:30  Connection refused by message broker 10.0.4.12:9092
       runbook: runbooks/keyword-connection-refused.md
  [P2] baggage-svc      queue:lag_growing            x4    since 2026-11-20 08:02:00  topic bag-sortation: lag rose 4 samples in a row (40 -> 1100)
       runbook: runbooks/queue-lag-growing.md
  [P2] payment-api      keyword:timeout              x4    since 2026-11-20 08:05:12  Timeout calling gateway after 5000ms
       runbook: runbooks/keyword-timeout.md
  [P2] baggage-svc      queue:consumer_lag           x2    since 2026-11-20 08:06:45  topic bag-sortation: lag peaked at 1100 (limit 500)
       runbook: runbooks/queue-consumer-lag.md
  [P2] baggage-svc      keyword:queue_backlog        x1    since 2026-11-20 08:08:00  Queue depth 1250 messages on bag-sortation topic
       runbook: runbooks/keyword-queue-backlog.md
  [P2] boarding-gw      silent_service               x1    since 2026-11-20 08:08:20  silent for 16 min
       runbook: runbooks/silent-service.md
  [P2] baggage-svc      queue:depth                  x1    since 2026-11-20 08:09:00  topic bag-sortation: depth peaked at 1400 (limit 1000)
       runbook: runbooks/queue-depth.md
  [P3] checkin-api      keyword:auth_failure         x1    since 2026-11-20 08:09:44  Authentication failed for kiosk K-12
       runbook: runbooks/keyword-auth-failure.md
```

Options:

```bash
python3 log_monitor.py app.log -c my-rules.json   # use your own rules
python3 log_monitor.py app.log --json incidents.json   # also save incidents as JSON
cat app.log | python3 log_monitor.py -   # read from stdin
```

The exit code is **2 when there is a P1 incident** and 0 otherwise, so a cron job or CI pipeline can react to it.

## Log format

```
YYYY-MM-DD HH:MM:SS LEVEL [service-name] message
```

Levels: `DEBUG`, `INFO`, `WARN`/`WARNING`, `ERROR`, `CRITICAL`. Lines in any other format are counted as unrecognised and skipped, never crashed on.

## Tested on a real Kafka broker

[`kafka_lag.py`](kafka_lag.py) reads **real consumer lag** from Kafka using Kafka's own command-line tools (`kafka-consumer-groups.sh --describe` and `kafka-get-offsets.sh`), the same ones a middleware support engineer uses on shift. It writes each sample as a metric line, so log-monitor can raise incidents from it. Still no Python packages needed.

[`demo/kafka-demo.sh`](demo/kafka-demo.sh) runs the whole thing on Kafka 4.3.2 (single node, KRaft mode):

1. Starts a broker and creates a `bag-sortation` topic (3 partitions) and a `bag-sortation.dlq` dead-letter topic.
2. Plays out a busy morning in 5 rounds: producers send bigger and bigger bursts of bag messages while the `baggage-svc` consumer group keeps up less and less.
3. In round 4, three bags fail routing and go to the dead-letter topic.
4. In round 5 the consumers catch up.
5. Samples the real lag after every round, then runs log-monitor on the samples.

```bash
export KAFKA_HOME=~/kafka/kafka_2.13-4.3.2
bash demo/kafka-demo.sh
```

Lag sampled from the broker (from a real run, [`demo/kafka-demo.log`](demo/kafka-demo.log)):

```
2026-11-27 13:59:29 INFO [baggage-svc] Queue metrics topic=bag-sortation depth=0 lag=0 dlq=0
2026-11-27 13:59:37 INFO [baggage-svc] Queue metrics topic=bag-sortation depth=150 lag=150 dlq=0
2026-11-27 13:59:44 INFO [baggage-svc] Queue metrics topic=bag-sortation depth=450 lag=450 dlq=0
2026-11-27 13:59:52 WARN [baggage-svc] Queue metrics topic=bag-sortation depth=1000 lag=1000 dlq=3
2026-11-27 13:59:59 WARN [baggage-svc] Queue metrics topic=bag-sortation depth=0 lag=0 dlq=3
```

log-monitor's report on it:

```
Parsed 5 lines (0 unrecognised)

SERVICE             INFO  WARN  ERROR  CRIT
baggage-svc            3     2      0     0

3 incident(s):
  [P1] baggage-svc      queue:dead_letters           x2    since 2026-11-27 13:59:52  topic bag-sortation: dlq peaked at 3 (limit 0)
       runbook: runbooks/queue-dead-letters.md
  [P2] baggage-svc      queue:lag_growing            x4    since 2026-11-27 13:59:29  topic bag-sortation: lag rose 4 samples in a row (0 -> 1000)
       runbook: runbooks/queue-lag-growing.md
  [P2] baggage-svc      queue:consumer_lag           x1    since 2026-11-27 13:59:52  topic bag-sortation: lag peaked at 1000 (limit 500)
       runbook: runbooks/queue-consumer-lag.md
```

The lag-growing alert fired before the hard limit was crossed, and the dead letters stayed a P1 even after the consumers caught up, because those 3 bags still need someone to handle them.

## Runbooks

Every incident points to a runbook in [`runbooks/`](runbooks/): what the alert means, what to check first, how to fix it, and when to escalate. This is how an on-call engineer gets from an alert to a fix quickly, at 3am, without guessing.

## The same rules in Splunk

In a real operations team these logs would go into a tool like Splunk. Here are the same detections written as Splunk searches (SPL). They assume the logs are indexed as `index=app sourcetype=app_logs`, and extract fields with `rex` so they work on the raw format above.

Shared field extraction, used at the start of each search:

```spl
index=app sourcetype=app_logs
| rex "^\S+ \S+ (?<log_level>[A-Z]+)\s+\[(?<service>[\w.-]+)\]\s+(?<msg>.*)$"
```

**Error spike** (5+ errors per service in 5 minutes; Splunk uses fixed 5-minute buckets here, the Python version uses a sliding window):

```spl
... | search log_level IN ("ERROR", "CRITICAL")
| bin _time span=5m
| stats count AS errors BY _time, service
| where errors >= 5
```

**Keyword alerts:**

```spl
... | eval rule=case(
        match(msg, "(?i)connection refused"), "connection_refused",
        match(msg, "(?i)timed? ?out"), "timeout",
        match(msg, "(?i)authentication failed|invalid token"), "auth_failure")
| where isnotnull(rule)
| stats count, min(_time) AS first_seen BY service, rule
| convert ctime(first_seen)
```

**Silent service** (no log line for 10+ minutes):

```spl
... | stats max(_time) AS last_seen BY service
| eval silent_min = round((now() - last_seen) / 60)
| where silent_min > 10
```

**Queue health:**

```spl
... | search msg="Queue metrics*"
| rex field=msg "topic=(?<topic>[\w.-]+) depth=(?<depth>\d+) lag=(?<lag>\d+) dlq=(?<dlq>\d+)"
| stats max(depth) AS max_depth, max(lag) AS max_lag, max(dlq) AS max_dlq BY service, topic
| where max_depth > 1000 OR max_lag > 500 OR max_dlq > 0
```

Saved as Splunk alerts on a 5-minute schedule, these would give the same P1–P3 picture as the Python tool.

## Tests

```bash
python3 -m unittest -v
```

## Ideas for next steps

- Follow mode (`tail -f`) for live monitoring
- Run `kafka_lag.py` on a schedule (cron or systemd timer) and alert a chat channel on P1
- Send P1 alerts to email or a chat webhook
- Read JSON logs and forward incidents to a ticketing tool such as ServiceNow
