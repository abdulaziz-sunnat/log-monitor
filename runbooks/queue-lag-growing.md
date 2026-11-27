# Consumer lag keeps growing

**Default priority:** P2 · **Rule:** `queue-lag-growing`

## What it means
Lag has risen for several samples in a row. Consumers are falling further behind, even if no hard limit is crossed yet. This is an early warning.

## First checks
1. Same checks as [queue-consumer-lag](queue-consumer-lag.md).
2. Check whether the trend started at a deployment or traffic change.

## Fix
- Act before the lag limit is hit: scale or fix consumers now.

## Escalate when
If the trend does not reverse within 2-3 more samples: raise to P1.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
