# Messages in dead-letter queue

**Default priority:** P1 · **Rule:** `queue-dead-letters`

## What it means
Some messages failed processing and were moved aside. Each one is work that did not happen (for example a bag that was not routed).

## First checks
1. Read a sample of the dead-lettered messages and the error recorded with them.
2. Check whether they share a cause (bad format, missing data, a downstream system down).
3. Count how many and since when.

## Fix
- Fix the cause first, then replay the messages from the dead-letter queue.
- If they can't be replayed safely, hand the list to the business team to handle manually.

## Escalate when
Any dead letters on a passenger- or baggage-critical topic: inform the operations duty manager, as there is real-world impact.

## Close the incident
- Confirm the alert has cleared on the next scan.
- Write a short note: what happened, cause, fix, time to recover.
