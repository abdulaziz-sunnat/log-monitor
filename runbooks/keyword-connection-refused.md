# Connection refused

**Default priority:** P1 · **Rule:** `keyword-connection-refused`

## What it means
A service tried to connect to another system and was rejected. The target is down, not listening, or blocked by a firewall.

## First checks
1. Note the host and port in the log line (for example a message broker on port 9092).
2. Check whether the target process is running and listening on that port.
3. Check recent firewall or network changes between the two hosts.
4. Check whether the service reconnected on its own (look for a 'Reconnected' line).

## Fix
- Restart the target service if it crashed, then confirm clients reconnect.
- If the broker is clustered, confirm the other nodes took over.

## Escalate when
Target still down after 10 minutes, or messages are piling up (see queue-depth and queue-consumer-lag): page the middleware on-call engineer.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
