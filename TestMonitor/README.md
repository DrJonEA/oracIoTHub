# MQTT production health checks

pytest-based checks against your live MQTT broker: connectivity, publish/
subscribe round trip, QoS delivery, retained messages, and latency. All
checks in a run share **one** MQTT connection (a session-scoped fixture in
`conftest.py`), rather than reconnecting per test.

## Install

```bash
pip install -r requirements.txt
```

## Configure

Everything is driven by environment variables (see the top of `conftest.py`
for the full list). Minimum required:

```bash
export MQTT_HOST=mqtt.internal.example.com
export MQTT_USE_TLS=true
export MQTT_CA_CERT=/etc/ssl/certs/ca-certificates.crt
export MQTT_USERNAME=healthcheck
export MQTT_PASSWORD=changeme
```

Use a **dedicated topic namespace** (`MQTT_TEST_TOPIC_ROOT`, default
`healthcheck/<client-id-prefix>`) and a low-privilege broker account scoped
to that namespace, so the checks can't touch real application topics.

## Run once, manually

```bash
pytest -v
```

## Run every 5 minutes in production

Don't loop inside Python for this - let the OS scheduler own the interval,
so a stuck run doesn't block the next one and you get standard process
supervision/logging.

### Option A: systemd timer (recommended)

```bash
sudo useradd --system --no-create-home mqtt-healthcheck
sudo mkdir -p /opt/mqtt-healthcheck /etc/mqtt-healthcheck /var/log/mqtt-healthcheck
sudo cp conftest.py test_mqtt_health.py pytest.ini run_healthcheck.sh /opt/mqtt-healthcheck/
sudo cp requirements.txt /opt/mqtt-healthcheck/
sudo chown -R mqtt-healthcheck:mqtt-healthcheck /var/log/mqtt-healthcheck

# install deps into a venv or system python at /opt/mqtt-healthcheck
sudo pip install -r /opt/mqtt-healthcheck/requirements.txt

# put your MQTT_* vars in /etc/mqtt-healthcheck/env (KEY=value, one per line)

sudo cp mqtt-healthcheck.service mqtt-healthcheck.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mqtt-healthcheck.timer

# check status / logs
systemctl list-timers mqtt-healthcheck.timer
journalctl -u mqtt-healthcheck.service -f
```

### Option B: cron

```
*/5 * * * * mqtt-healthcheck MQTT_HOST=mqtt.internal.example.com ... /opt/mqtt-healthcheck/run_healthcheck.sh
```
(In practice, source the env file from the cron entry rather than inlining
every variable.)

## Alerting / monitoring integration

- `run_healthcheck.sh` exits non-zero on any check failure - point your
  usual "did this cron/service fail" alerting at it (systemd:
  `OnFailure=` on the service; cron: mail/monitoring wrapper).
- `pytest.ini` writes a JUnit XML report (`/var/log/mqtt-healthcheck/report.xml`)
  each run - many CI/monitoring dashboards can ingest this directly.
- The wrapper optionally writes a Prometheus textfile-collector metric
  (`mqtt_healthcheck_success`, `mqtt_healthcheck_last_run_timestamp_seconds`)
  if `/var/lib/node_exporter/textfile_collector` exists - drop it if you
  don't use node_exporter.

## Extending

Add new checks as plain `test_*` functions in `test_mqtt_health.py` that
take the `mqtt_client` and/or `test_topic_root` fixtures - they'll reuse
the same connection automatically. Good candidates: ACL/auth checks (a
low-priv client should be *rejected* from a restricted topic), TLS cert
expiry, message ordering under QoS 2, broker-side retained-message cleanup.
