# log-monitor

A small Python tool that reads application logs and turns them into **prioritised incidents** (P1–P3), the way an IT operations or support team triages alerts.

I built it after a year in airport operations, where one slow payment gateway or a dropped baggage broker meant queues at every counter. The sample data imitates that kind of system (check-in, baggage, boarding, payments, and a message broker between them). All of it is made up.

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

Needs Python 3.9+ and no other packages.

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
- Read metrics straight from Kafka (consumer group lag) instead of from log lines
- Send P1 alerts to email or a chat webhook
- Read JSON logs and forward incidents to a ticketing tool such as ServiceNow
