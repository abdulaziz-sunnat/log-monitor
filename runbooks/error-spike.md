# Error spike

**Default priority:** P1 · **Rule:** `error-spike`

## What it means
One service is logging many errors in a short window. Users are probably already affected.

## First checks
1. Open the service's recent logs and find the most common error message.
2. Check whether a deployment or config change went out in the last hour.
3. Check the service's dependencies (database, gateway, broker): is the error coming from them?
4. Check CPU, memory and disk on the hosts running the service.

## Fix
- If a recent deployment caused it, roll back.
- If a dependency is down, follow that dependency's runbook and fail over if possible.
- Restart the service only if it is stuck and a restart is a known-safe fix.

## Escalate when
Not falling within 15 minutes, or customer-facing (check-in, payments, boarding): page the on-call engineer for the service and open a major incident.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
