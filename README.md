# log-monitor

A small Python tool that reads application logs and turns them into **prioritised incidents** (P1–P3), the way an IT operations or support team triages alerts.

I built it after a year in airport operations, where one slow payment gateway or a dropped baggage broker meant queues at every counter. The sample data imitates that kind of system (check-in, baggage, boarding, payments). All of it is made up.

## What it detects

| Rule | What it means | Example |
|---|---|---|
| **Error spike** | A service logs too many errors in a short window | 5 payment errors in 5 minutes → **P1** |
| **Keyword alerts** | Known bad messages, matched with regex | `Connection refused` → **P1**, `Timeout` → **P2** |
| **Silent service** | A service that should be logging has gone quiet | No heartbeat from `boarding-gw` for 10+ min → **P2** |

All thresholds, patterns and priorities live in [`config.json`](config.json), so you can tune them without touching the code.

## Run it

Needs Python 3.9+ and no other packages.

```bash
python3 log_monitor.py sample.log
```

```
Parsed 25 lines (1 unrecognised)

SERVICE             INFO  WARN  ERROR  CRIT
baggage-svc            4     1      0     1
boarding-gw            3     0      0     0
checkin-api            7     0      1     0
payment-api            2     1      5     0

6 incident(s):
  [P1] payment-api      error_spike                  x5    since 2026-11-20 08:05:12  5 errors within 5 min
  [P1] baggage-svc      keyword:connection_refused   x1    since 2026-11-20 08:11:30  Connection refused by message broker ...
  [P2] payment-api      keyword:timeout              x4    since 2026-11-20 08:05:12  Timeout calling gateway after 5000ms
  [P2] baggage-svc      keyword:queue_backlog        x1    since 2026-11-20 08:08:00  Queue depth 1250 messages on bag-sortation topic
  [P2] boarding-gw      silent_service               x1    since 2026-11-20 08:08:20  silent for 16 min
  [P3] checkin-api      keyword:auth_failure         x1    since 2026-11-20 08:09:44  Authentication failed for kiosk K-12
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

## Tests

```bash
python3 -m unittest -v
```

## Ideas for next steps

- Follow mode (`tail -f`) for live monitoring
- Send P1 alerts to email or a chat webhook
- Read JSON logs and forward incidents to a ticketing tool such as ServiceNow
