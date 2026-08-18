"""
Shared pytest fixtures for MQTT production health checks.

Configuration is read entirely from environment variables so the same
test suite can run unmodified across environments (staging, prod, etc.)

  MQTT_HOST              broker hostname (required)
  MQTT_PORT              broker port (default: 8883 if TLS else 1883)
  MQTT_USER          (optional)
  MQTT_PASSWD          (optional)
  MQTT_USE_TLS           "true"/"false" (default: false)
  MQTT_CA_CERT           path to CA cert bundle, required if TLS enabled
  MQTT_CLIENT  prefix for the generated client id (default: "healthcheck")
  MQTT_TEST_TOPIC_ROOT   topic namespace tests are allowed to use
                         (default: "healthcheck/<client-id-prefix>")
  MQTT_CONNECT_TIMEOUT   seconds to wait for CONNACK (default: 10)
"""

import inspect
import os
import ssl
import threading
import time
import queue
import uuid
import json

import pytest
import paho.mqtt.client as mqtt
import paho.mqtt as paho


def _env_bool(name, default=False):
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


@pytest.fixture(scope="session")
def mqtt_config():
    use_tls = _env_bool("MQTT_USE_TLS", False)
    host = os.environ.get("MQTT_HOST")
    if not host:
        pytest.exit("MQTT_HOST is not set - cannot run health checks", returncode=2)

    print("Paho MQTT version: " + paho.__version__ +  " Paho MQTT file: " +  mqtt.__file__)
    return {
        "host": host,
        "port": int(os.environ.get("MQTT_PORT", 8883 if use_tls else 1883)),
        "username": os.environ.get("MQTT_USER"),
        "password": os.environ.get("MQTT_PASSWD"),
        "use_tls": use_tls,
        "ca_cert": os.environ.get("MQTT_CA_CERT"),
        "client_id_prefix": os.environ.get("MQTT_CLIENT", "healthcheck"),
        "connect_timeout": float(os.environ.get("MQTT_CONNECT_TIMEOUT", 10)),
    }


class MessageBus:
    """Captures inbound messages, keyed by topic, so tests can await them."""

    def __init__(self):
        self._queues = {}
        self._topic_matches = getattr(mqtt, 'topic_matches_sub', None)

    def queue_for(self, topic):
        return self._queues.setdefault(topic, queue.Queue())

    def remove_queue(self, topic):
        self._queues.pop(topic, None)

    def _matches(self, subscription, topic):
        if self._topic_matches is not None:
            return self._topic_matches(subscription, topic)

        sub_parts = subscription.split('/')
        topic_parts = topic.split('/')

        for index, sub_part in enumerate(sub_parts):
            if sub_part == '#':
                return True
            if index >= len(topic_parts):
                return False
            if sub_part == '+':
                continue
            if sub_part != topic_parts[index]:
                return False

        return len(topic_parts) == len(sub_parts)

    def dispatch(self, msg):
        q = self._queues.get(msg.topic)
        if q is not None:
            q.put(msg)
            return

        for subscription, q in self._queues.items():
            if self._matches(subscription, msg.topic):
                q.put(msg)

    def wait_for(self, topic, timeout):
        q = self.queue_for(topic)
        try:
            return q.get(timeout=timeout)
        except queue.Empty:
            return None


def _collect_failed_test_names(session):
    """Return a list of failing test node IDs for the current session."""
    failed_tests = []
    for item in session.items:
        failed_name = getattr(item, "_failed_test_name", None)
        if failed_name:
            failed_tests.append(failed_name)

    if failed_tests:
        return failed_tests

    stats = session.config.pluginmanager.get_plugin("terminalreporter").stats
    for failed in stats.get("failed", []):
        nodeid = getattr(failed, "nodeid", None)
        if nodeid:
            failed_tests.append(nodeid)
    return failed_tests


@pytest.fixture(scope="session")
def mqtt_client(mqtt_config, request):
    """
    One MQTT connection, shared by every test in the run (session scope).
    Each 5-minute invocation opens exactly one connection, runs all checks
    over it, then cleanly disconnects - rather than reconnecting per test.
    """
    #client_id = f"{mqtt_config['client_id_prefix']}-{uuid.uuid4().hex[:8]}"
    client_id = mqtt_config["client_id_prefix"]

    def _supports_callback_api_v2():
        # Some system-installed paho-mqtt builds report 2.1.0 but still reject
        # callback_api_version=2 at runtime, so avoid using it for those packages.
        runtime_path = getattr(mqtt, '__file__', '')
        if runtime_path.startswith('/usr/lib/python3/dist-packages/'):
            return False
        try:
            sig = inspect.signature(mqtt.Client.__init__)
            return "callback_api_version" in sig.parameters
        except (TypeError, ValueError):
            return False

    def _create_client(use_v2):
        if use_v2:
            return mqtt.Client(
                client_id=client_id,
                clean_session=True,
                callback_api_version=2,
            )
        return mqtt.Client(client_id=client_id, clean_session=True)

    client = _create_client(_supports_callback_api_v2())
    client.bus = MessageBus()
    client.connected_rc = None

    if mqtt_config["username"]:
        client.username_pw_set(mqtt_config["username"], mqtt_config["password"])

    if mqtt_config["use_tls"]:
        client.tls_set(
            ca_certs=mqtt_config["ca_cert"],
            tls_version=ssl.PROTOCOL_TLS_CLIENT,
        )

    def on_connect(c, userdata, flags, rc, properties=None):
        c.connected_rc = rc

    def on_message(c, userdata, msg):
        c.bus.dispatch(msg)

    def on_disconnect(c, userdata, rc, properties=None):
        pass

    def on_publish(c, userdata, mid, properties=None):
        pass

    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    client.on_publish = on_publish

    print(f"Connecting to MQTT broker {mqtt_config['host']}:{mqtt_config['port']}...")
    print(f"  client_id={client_id} username={mqtt_config['username']} use_tls={mqtt_config['use_tls']}")
    try:
        client.connect(mqtt_config['host'], mqtt_config['port'], keepalive=30)
    except RuntimeError as exc:
        if "Unsupported callback API version" in str(exc):
            client = _create_client(False)
            client.bus = MessageBus()
            client.connected_rc = None
            client.on_connect = on_connect
            client.on_message = on_message
            client.on_disconnect = on_disconnect
            client.on_publish = on_publish
            client.connect(mqtt_config['host'], mqtt_config['port'], keepalive=30)
        else:
            raise

    client.loop_start()

    deadline = time.monotonic() + mqtt_config["connect_timeout"]
    while client.connected_rc is None and time.monotonic() < deadline:
        time.sleep(0.05)

    if client.connected_rc is None:
        client.loop_stop()
        pytest.exit("Timed out waiting for CONNACK from broker", returncode=2)
    if client.connected_rc != 0:
        client.loop_stop()
        pytest.exit(f"Broker rejected connection, rc={client.connected_rc}", returncode=2)

    request.session.mqtt_client = client
    yield client

    stats = request.session.config.pluginmanager.get_plugin("terminalreporter").stats
    passed_count = len(stats.get("passed", []))
    failed_count = len(stats.get("failed", []))
    skipped_count = len(stats.get("skipped", []))
    failed_tests = _collect_failed_test_names(request.session)

    log_topic = "GRP/ALL/LOG"
    payload = {
        "source": client_id,
        "service": "monitor",
        "sourceTS": int(time.time()),
        "level": "info",
        "msg": "Passed: %d | Skipped: %d | Failed: %d "
            % (passed_count, skipped_count, failed_count), 
        "detail": json.dumps(failed_tests),
    }

    if (failed_count > 0):
        payload["level"] = "error"

    try:
        client.publish(log_topic, json.dumps(payload), qos=1)
        client.loop_misc()
    except Exception as exc:
        print(f"Failed to publish MQTT summary: {exc}")
    finally:
        client.loop_stop()
        client.disconnect()


@pytest.fixture(scope="session")
def test_topic_root(mqtt_config):
    return os.environ.get(
        "MQTT_TEST_TOPIC_ROOT", f"TNG/monitor/{mqtt_config['client_id_prefix']}"
    )
    
    
def pytest_runtest_makereport(item, call):
    """Record failed test names for the final session summary."""
    if call.when == "call" and call.excinfo is not None:
        item._failed_test_name = item.nodeid


def pytest_sessionfinish(session, exitstatus):
    """
    Callback executed after the entire test run completes.
    Provides access to session-level test results.
    """
    stats = session.config.pluginmanager.get_plugin("terminalreporter").stats

    passed_count = len(stats.get("passed", []))
    failed_count = len(stats.get("failed", []))
    skipped_count = len(stats.get("skipped", []))

    print(f"\n--- Custom Test Summary Callback ---")
    print(f"Exit Status Code: {exitstatus}")
    print(f"Passed: {passed_count} | Failed: {failed_count} | Skipped: {skipped_count}")

    failed_tests = _collect_failed_test_names(session)

    if failed_tests:
        print("Failed tests:")
        for test_name in failed_tests:
            print(f"  - {test_name}")
    else:
        print("Failed tests: none")
