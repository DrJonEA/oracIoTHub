# syntax=docker/dockerfile:1



FROM haproxy:2.3
ARG WebCerts
ENV WebCerts="${WebCerts}"

COPY haproxy.cfg /usr/local/etc/haproxy/haproxy.cfg


COPY web-certs.pem  /usr/local/etc/certs/web-certs.pem
COPY mqtt-certs.pem /usr/local/etc/certs/mqtt-certs.pem
