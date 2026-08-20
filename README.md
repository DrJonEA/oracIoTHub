# OracIoTHub: an MQTT Broker Environment for a Local Cloud

This project automates the deployment of a local MQTT broker and IoT Twin Manager.
It uses EMQX as the broker and the TwinThing framework to manage device digital twins.
All services are deployed in Docker containers.

## Services Deployed

- EMQX Enterprise 6.2.2 - MQTT broker
- HAProxy - Proxies services to the host domain and provides TLS support
- Twin Manager - Manages IoT device digital twins
- Test Monitor - Runs environment checks every five minutes

## Supporting Services

- Docker and Docker Compose V2
- MySQL database

## Deployment
Automated deployment for my environment is done with Ansible. Roles are defined in the
`ansible` folder. These roles depend on other environment-specific roles that may not be
public, so treat them as a guide rather than as an out-of-the-box deployment.

The automation scripts create and populate the database tables, build the Docker images,
and deploy the services.

The Ansible deployment creates the `.env` file in the repository root. It provides the database,
MQTT, TLS, and deployment values referenced by `docker-compose.yaml`. Do not commit the generated
file because it contains credentials.

To start the Compose deployment:

```bash
docker compose config
docker compose up --build -d
docker compose logs -f
```

The Twin Manager and Test Monitor use separate MQTT usernames, passwords, and client IDs.
The Test Monitor runs its checks every five minutes using Supercronic.

## To Do and Vulnerabilities
- Non-TLS services are currently exposed through the proxy.
- TLS certificate-domain validation is not currently implemented.
- The EMQX 4.3 to 6.2.2 migration is only minimally complete. The current
	authentication query treats a missing password salt as an empty string rather than
	storing and managing salts in the database or Ansible automation. This should be
	addressed before treating the deployment as production-ready.
- EMQX Enterprise licensing and the initial dashboard credentials must be managed
	separately from this repository.
- No documented backup, restore, upgrade, or rollback procedure is currently provided.
