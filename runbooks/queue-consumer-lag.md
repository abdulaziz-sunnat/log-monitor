# Consumer lag too high

**Default priority:** P2 · **Rule:** `queue-consumer-lag`

## What it means
Consumers are reading messages too far behind the latest ones. Downstream systems are working with old data.

## First checks
1. Check which consumer group is lagging and on which partitions.
2. Check the consumer hosts for CPU, memory or slow downstream calls.
3. Check for a rebalance loop (consumers repeatedly joining and leaving the group).

## Fix
- Fix or restart the slow consumer.
- Scale out consumers if the partition count allows it.

## Escalate when
Lag still growing after 15 minutes (see [queue-lag-growing](queue-lag-growing.md)): page the middleware on-call engineer.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
