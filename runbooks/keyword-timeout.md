# Timeout

**Default priority:** P2 · **Rule:** `keyword-timeout`

## What it means
A service is waiting too long for something it calls (a gateway, database or another API).

## First checks
1. Find which downstream call is timing out (the log line names it).
2. Check that downstream system's health and response times.
3. Check network reachability from the service host (ping, traceroute, port check).

## Fix
- If the downstream system is slow, follow its runbook.
- If timeouts are rare and retries succeed, watch it and note it in the shift log.

## Escalate when
More than 10 timeouts in 5 minutes, or it turns into an error spike: raise to P1 and contact the owning team of the downstream system.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
