# Queue depth too high

**Default priority:** P2 · **Rule:** `queue-depth`

## What it means
More messages are waiting in a topic than normal. Producers are sending faster than consumers can process.

## First checks
1. Check that consumers are running and connected (consumer group status).
2. Compare producer rate with consumer rate: was there a traffic burst?
3. Look for errors in the consumer's own logs.

## Fix
- If consumers are down, restart them.
- If it is a genuine burst, add consumer instances (within the topic's partition count) and watch depth come down.

## Escalate when
Depth still rising after 15 minutes, or the topic is time-critical (baggage sortation, boarding): raise to P1 and page the middleware on-call engineer.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
