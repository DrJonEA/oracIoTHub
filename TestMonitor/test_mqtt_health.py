"""
Production environment checks for the MQTT setup.

These run as pytest "tests" but are really synthetic health checks - each
one exercises real broker/environment behaviour (connectivity, pub/sub
round trip, QoS, retained messages, latency) using the single shared
connection provided by conftest.mqtt_client.
"""

import os
import time
import uuid

from TestMonitor.conftest import test_topic_root
import pytest


LATENCY_THRESHOLD_SECONDS = 2.0


def test_broker_connection_established(mqtt_client):
    """The shared client from conftest connected successfully (rc == 0)."""
    assert mqtt_client.is_connected()
    assert mqtt_client.connected_rc == 0


def test_publish_subscribe_roundtrip(mqtt_client, test_topic_root):
    """A message published to a topic is received by our own subscription."""
    topic = f"{test_topic_root}/roundtrip"
    payload = f"ping-{uuid.uuid4().hex}"

    mqtt_client.bus.queue_for(topic)  # create queue before SUBACK/publish race
    mqtt_client.subscribe(topic, qos=1)
    time.sleep(0.2)  # let SUBACK land

    mqtt_client.publish(topic, payload, qos=1)

    msg = mqtt_client.bus.wait_for(topic, timeout=5)
    assert msg is not None, f"no message received on {topic} within timeout"
    assert msg.payload.decode() == payload

    mqtt_client.unsubscribe(topic)
    mqtt_client.bus.remove_queue(topic)


def test_qos1_round_trip_latency(mqtt_client, test_topic_root):
    """End-to-end publish -> receive latency stays within budget."""
    topic = f"{test_topic_root}/latency"
    mqtt_client.bus.queue_for(topic)
    mqtt_client.subscribe(topic, qos=1)
    time.sleep(0.2)

    start = time.monotonic()
    mqtt_client.publish(topic, str(start), qos=1)
    msg = mqtt_client.bus.wait_for(topic, timeout=5)
    elapsed = time.monotonic() - start

    assert msg is not None, "no message received for latency check"
    assert elapsed < LATENCY_THRESHOLD_SECONDS, (
        f"round trip took {elapsed:.3f}s, budget is {LATENCY_THRESHOLD_SECONDS}s"
    )

    mqtt_client.unsubscribe(topic)
    mqtt_client.bus.remove_queue(topic)


def test_retained_message_delivery(mqtt_client, test_topic_root):
    """A retained publish is delivered immediately to a fresh subscription."""
    topic = f"{test_topic_root}/retained"
    payload = f"retained-{uuid.uuid4().hex}"

    mqtt_client.publish(topic, payload, qos=1, retain=True)
    time.sleep(0.3)

    mqtt_client.bus.queue_for(topic)
    mqtt_client.subscribe(topic, qos=1)

    msg = mqtt_client.bus.wait_for(topic, timeout=5)
    assert msg is not None, "retained message was not delivered on subscribe"
    assert msg.retain == 1, f"expected retained message flag to be 1, got {msg.retain!r}"
    assert msg.payload.decode() == payload

    # clean up: clear the retained message so it doesn't linger forever
    mqtt_client.publish(topic, payload=None, qos=1, retain=True)
    mqtt_client.unsubscribe(topic)
    mqtt_client.bus.remove_queue(topic)


def test_ping_all(mqtt_client, test_topic_root):
    """Ping All Things on the Broke"""
    ping_topic = "GRP/ALL/TPC/PING"
    pong_topic = "TNG/+/TPC/PONG"
    payload = "{id=%d}"%uuid.uuid4()

    mqtt_client.bus.queue_for(pong_topic)  # create queue before SUBACK/publish race
    mqtt_client.subscribe(pong_topic, qos=1)
    time.sleep(0.2)  # let SUBACK land

    mqtt_client.publish(ping_topic, payload, qos=1)

    msg = mqtt_client.bus.wait_for(pong_topic, timeout=5)
    assert msg is not None, f"no message received on {pong_topic} within timeout"
    assert msg.payload.decode() == payload

    mqtt_client.unsubscribe(pong_topic)
    mqtt_client.bus.remove_queue(pong_topic)

def test_ping_twinmgt(mqtt_client, test_topic_root):
    """Ping the Twin Manager"""
    ping_topic = "TNG/twinmgt/TPC/PING"
    pong_topic = "TNG/twinmgt/TPC/PONG"
    payload = "{id=%d}"%uuid.uuid4()

    mqtt_client.bus.queue_for(pong_topic)  # create queue before SUBACK/publish race
    mqtt_client.subscribe(pong_topic, qos=1)
    time.sleep(0.2)  # let SUBACK land

    mqtt_client.publish(ping_topic, payload, qos=1)

    msg = mqtt_client.bus.wait_for(pong_topic, timeout=5)
    assert msg is not None, f"no message received on {pong_topic} within timeout"
    assert msg.payload.decode() == payload

    mqtt_client.unsubscribe(pong_topic)
    mqtt_client.bus.remove_queue(pong_topic)
    
#def test_fail(mqtt_client, test_topic_root):
#    return 0 == mqtt_client[5]


@pytest.mark.skipif(
    not os.environ.get("MQTT_USE_TLS"), reason="TLS not enabled for this broker"
)
def test_tls_certificate_not_expiring_soon(mqtt_config):
    """
    Placeholder: wire this up to check your broker's cert expiry via
    ssl.get_server_certificate((host, port)) + cryptography.x509 if you
    want an early warning before a cert-expiry outage.
    """
    pytest.skip("implement against your broker's certificate chain")