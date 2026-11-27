# Silent service

**Default priority:** P2 · **Rule:** `silent-service`

## What it means
A service that should log regularly (at least a heartbeat) has gone quiet. It may have crashed or hung, or its logs are no longer being collected.

## First checks
1. Check whether the process is running.
2. Check whether it still answers its health check.
3. Check whether logs are still being shipped (is the log agent running? is the disk full?).

## Fix
- If the process is down or hung, restart it and confirm logs resume.
- If only log shipping is broken, fix the log agent; the service itself may be fine.

## Escalate when
Service down for more than 10 minutes, or it is on the passenger path (check-in, boarding): page the service owner.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
