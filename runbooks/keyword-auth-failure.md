# Authentication failure

**Default priority:** P3 · **Rule:** `keyword-auth-failure`

## What it means
A client or device failed to log in, or used an invalid token.

## First checks
1. Note the client (kiosk, user or API key) in the log line.
2. Check if it is one client or many. Many at once can mean an expired certificate or a wider outage.
3. Check for a recent password, key or certificate rotation.

## Fix
- Single device: reset its credentials or re-enrol it.
- Expired certificate or key: renew it and restart the affected clients.

## Escalate when
Many clients at once, or repeated failures from an unknown source: treat as a possible security event and inform the security team.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
