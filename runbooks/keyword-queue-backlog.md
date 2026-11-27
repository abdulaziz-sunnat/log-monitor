# Queue backlog (text alert)

**Default priority:** P2 · **Rule:** `keyword-queue-backlog`

## What it means
A service reported a large number of waiting messages in its own log text.

## First checks
1. Follow [queue-depth](queue-depth.md); this is the same problem reported as text instead of metrics.

## Fix
- See [queue-depth](queue-depth.md).

## Escalate when
See [queue-depth](queue-depth.md).

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
