#!/usr/bin/env bash
set -euo pipefail

# Invoked every 5 minutes by the systemd timer (or cron).
# Exit code 0 = all checks passed, non-zero = failure (alertable).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

: "${MQTT_HOST:?MQTT_HOST must be set}"

LOG_DIR="/var/log/mqtt-healthcheck"
mkdir -p "$LOG_DIR"

set +e
pytest --junitxml="$LOG_DIR/report.xml" -q > "$LOG_DIR/last-run.log" 2>&1
STATUS=$?
set -e

# Optional: expose result to Prometheus node_exporter's textfile collector
TEXTFILE_DIR="/var/lib/node_exporter/textfile_collector"
if [ -d "$TEXTFILE_DIR" ]; then
  TMP="$TEXTFILE_DIR/mqtt_healthcheck.prom.$$"
  {
    echo "mqtt_healthcheck_last_run_timestamp_seconds $(date +%s)"
    echo "mqtt_healthcheck_success $([ $STATUS -eq 0 ] && echo 1 || echo 0)"
  } > "$TMP"
  mv "$TMP" "$TEXTFILE_DIR/mqtt_healthcheck.prom"
fi

exit $STATUS
