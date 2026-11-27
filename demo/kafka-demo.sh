#!/usr/bin/env bash
# Real Kafka demo for log-monitor.
#
# Starts a single-node Kafka broker (KRaft mode, no ZooKeeper), creates a
# baggage-sortation topic with a dead-letter topic, then plays out a busy
# morning: producers send bigger and bigger bursts while the consumer group
# keeps up less and less, and a few bad messages land in the dead-letter topic.
# kafka_lag.py samples the real consumer lag after every round, and
# log_monitor.py turns those samples into incidents.
#
# Usage:  KAFKA_HOME=~/kafka/kafka_2.13-4.3.2 bash demo/kafka-demo.sh
set -euo pipefail

: "${KAFKA_HOME:?set KAFKA_HOME to your Kafka folder}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$KAFKA_HOME/bin"
BOOT="localhost:9092"
TOPIC="bag-sortation"
GROUP="baggage-svc"
DATA_DIR="$(mktemp -d)"
OUT="$HERE/demo/kafka-demo.log"

cleanup() {
  "$BIN/kafka-server-stop.sh" >/dev/null 2>&1 || true
  rm -rf "$DATA_DIR"
}
trap cleanup EXIT

echo "== Starting Kafka broker (data in $DATA_DIR)"
sed "s#^log.dirs=.*#log.dirs=$DATA_DIR#" "$KAFKA_HOME/config/server.properties" > "$DATA_DIR/server.properties"
"$BIN/kafka-storage.sh" format --standalone -t "$("$BIN/kafka-storage.sh" random-uuid)" \
  -c "$DATA_DIR/server.properties" >/dev/null
"$BIN/kafka-server-start.sh" -daemon "$DATA_DIR/server.properties"
for _ in $(seq 1 30); do
  "$BIN/kafka-topics.sh" --bootstrap-server "$BOOT" --list >/dev/null 2>&1 && break
  sleep 1
done

echo "== Creating topics"
"$BIN/kafka-topics.sh" --bootstrap-server "$BOOT" --create --topic "$TOPIC" --partitions 3 >/dev/null
"$BIN/kafka-topics.sh" --bootstrap-server "$BOOT" --create --topic "$TOPIC.dlq" --partitions 1 >/dev/null

produce() {  # producers send N bag messages
  seq 1 "$1" | sed 's/^/{"bag":"BAG/; s/$/","flight":"XY101","dest":"belt-4"}/' \
    | "$BIN/kafka-console-producer.sh" --bootstrap-server "$BOOT" --topic "$TOPIC" >/dev/null
}
consume() {  # the consumer group processes up to N messages
  "$BIN/kafka-console-consumer.sh" --bootstrap-server "$BOOT" --topic "$TOPIC" --group "$GROUP" \
    --from-beginning --max-messages "$1" --timeout-ms 10000 >/dev/null 2>&1 || true
}
sample() {
  python3 "$HERE/kafka_lag.py" --kafka-home "$KAFKA_HOME" --bootstrap "$BOOT" \
    --group "$GROUP" --topic "$TOPIC" >> "$OUT"
}

: > "$OUT"
#        produced  consumed   (lag grows each round, then recovers)
ROUNDS=("100 100" "300 150" "500 200" "800 250" "200 1200")
n=0
for round in "${ROUNDS[@]}"; do
  n=$((n + 1))
  read -r made used <<< "$round"
  echo "== Round $n: produce $made, consume $used"
  produce "$made"
  consume "$used"
  if [ "$n" -eq 4 ]; then
    echo "== Round $n: 3 bags fail routing and go to the dead-letter topic"
    printf '{"bag":"BAG9001","error":"unknown destination"}\n{"bag":"BAG9002","error":"unknown destination"}\n{"bag":"BAG9003","error":"missing flight"}\n' \
      | "$BIN/kafka-console-producer.sh" --bootstrap-server "$BOOT" --topic "$TOPIC.dlq" >/dev/null
  fi
  sample
done

echo
echo "== Samples written to demo/kafka-demo.log:"
cat "$OUT"
echo
echo "== log-monitor report:"
python3 "$HERE/log_monitor.py" "$OUT" -c "$HERE/demo/kafka-config.json" || true
