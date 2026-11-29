# Local Container Service Platform

A local-first DevOps project that runs multiple instances of a Flask dummy service in Docker containers, distributes requests with Traefik, checks service health, collects metrics with Prometheus and cAdvisor, visualizes metrics in Grafana, and automatically adjusts the number of application replicas using a Python autoscaler.

The initial deployment runs on Windows with Docker Desktop. AWS is a possible future extension, not a requirement for the local implementation.

## 1. Problem statement

> Develop a platform that deploys multiple instances of a dummy service across local containers and distributes requests using a load-balancing strategy. Students can additionally implement service health checking and automatic scaling as advanced features.

This project addresses the core requirement and adds health checking, monitoring, and metric-based autoscaling.

## 2. Architecture

```text
                         Browser / Load Generator
                                    |
                                    v
                           http://localhost:80
                                    |
                                    v
                           +----------------+
                           |     Traefik    |
                           | Load Balancer  |
                           +--------+-------+
                                    |
                         Docker network: platform
                                    |
                      +-------------+-------------+
                      |             |             |
                      v             v             v
                   +------+      +------+      +------+
                   | app  |      | app  |      | app  |
                   |  #1  |      |  #2  |      |  #N  |
                   +--+---+      +--+---+      +--+---+
                      |             |             |
                      +-------------+-------------+
                                    |
                      +-------------+-------------+
                      |                           |
                      v                           v
              +---------------+           +---------------+
              |  Flask metrics|           |    cAdvisor   |
              |    /metrics   |           | CPU / memory  |
              +-------+-------+           +-------+-------+
                      |                           |
                      +-------------+-------------+
                                    |
                                    v
                             +-------------+
                             | Prometheus  |
                             +------+------+
                                    |
                       +------------+------------+
                       |                         |
                       v                         v
                +-------------+          +---------------+
                |   Grafana   |          | Python        |
                | Dashboards  |          | Autoscaler    |
                +-------------+          +-------+-------+
                                                 |
                                                 v
                                      Docker Compose scaling
```

### Components

- **Flask:** small dummy web service, container identity, health endpoint, and application metrics.
- **Docker / Docker Compose:** builds and runs the service replicas and supporting components.
- **Traefik:** application entry point, load balancer, Docker service discovery, and backend health checking.
- **Prometheus:** scrapes and stores metrics.
- **cAdvisor:** exposes container resource metrics such as CPU and memory.
- **Grafana:** visualizes metrics in dashboards.
- **Python autoscaler:** queries Prometheus, applies thresholds and cooldowns, and changes the number of `app` replicas through Docker Compose.

## 3. Host ports

Only the following services need host-published ports:

| Port | Purpose |
|---|---|
| `80` | Application through Traefik |
| `9090` | Prometheus UI |
| `3000` | Grafana UI |

Prometheus, cAdvisor, and the application can communicate over the internal Docker network. cAdvisor does not need a host-published port for Prometheus to scrape it.

## 4. Start and stop

Run commands from the project root.

Validate the Compose file:

```powershell
docker compose config
```

Build and start the initial three application replicas:

```powershell
docker compose up --build -d --scale app=3
```

Inspect running containers:

```powershell
docker compose ps
```

View logs:

```powershell
docker compose logs -f app
docker compose logs -f traefik
docker compose logs -f prometheus
```

Stop the platform:

```powershell
docker compose down
```

Persistent Grafana data is stored in a named Docker volume. `docker compose down -v` also removes named volumes, so do not use `-v` unless you intentionally want to remove that stored data.

## 5. Application endpoints

| Endpoint | Purpose |
|---|---|
| `/` | Small browser UI showing the serving instance |
| `/api` | JSON response identifying the serving instance |
| `/health` | Health-check endpoint |
| `/metrics` | Prometheus-format application metrics |

Example `/api` response:

```json
{
  "service": "dummy-service",
  "container": "a-unique-container-hostname",
  "hostname": "a-unique-container-hostname",
  "status": "running",
  "timestamp": 1780000000.0
}
```

The container identity should come from the container hostname (or an equivalent unique runtime identifier). Do not assign the same fixed `CONTAINER_ID` to every scaled replica.

## 6. Health checking

There are two related checks:

1. **Docker health check:** calls `/health` inside each application container and records its health state.
2. **Traefik backend health check:** calls `/health` on each discovered backend and stops sending normal requests to a backend when Traefik considers it unhealthy.

A health check identifies whether an instance is responding correctly. It does not, by itself, restart a failed container or scale the service. Recovery and scaling policies are separate concerns.

## 7. Monitoring and metrics

Prometheus scrapes the application metrics endpoint and cAdvisor's metrics endpoint. Use Docker-internal service names for scrape targets; do not use host-published ports for communication between containers on the same Compose network.

Application metrics include:

- Total HTTP requests, labelled by method, endpoint, and container.
- Python process metrics exported by the Prometheus Python client.

cAdvisor provides container resource metrics, including CPU usage counters and memory usage. Exact metric labels can vary by cAdvisor and Docker environment, so verify the labels in Prometheus before writing dashboard queries or autoscaler filters.

Example PromQL queries:

Total requests:

```promql
http_requests_total
```

Request rate over the last minute:

```promql
sum(rate(http_requests_total[1m]))
```

Container memory usage:

```promql
container_memory_usage_bytes
```

Container CPU usage rate:

```promql
rate(container_cpu_usage_seconds_total[1m])
```

Filter container CPU and memory by the Docker Compose service label once verified in the local Prometheus series. Avoid relying on hard-coded names such as `cont-1`, `cont-2`, and `cont-3`, because replicas are created and removed dynamically.

## 8. Grafana

Open Grafana at `http://localhost:3000`.

For a local development installation, the initial login is commonly `admin` / `admin`; Grafana may ask you to change the password. Use a non-default password if the service is accessible beyond your local machine.

Add Prometheus as a data source with this URL:

```text
http://prometheus:9090
```

Do not use `http://localhost:9090` inside Grafana's data source settings: `localhost` would refer to the Grafana container itself.

The dashboard should eventually show:

- Total request rate
- Request rate by endpoint
- CPU usage per application replica
- Memory usage per application replica
- Current application replica count
- Healthy/unhealthy replica information where reliable metrics are available
- Autoscaler decisions and scaling events

## 9. Automatic scaling design

The autoscaler will run as a local Python process initially. It will query the Prometheus HTTP API and change the desired number of `app` replicas using Docker Compose.

Initial policy (tunable):

```python
MIN_REPLICAS = 3
MAX_REPLICAS = 10
SCALE_UP_THRESHOLD = 70.0
SCALE_DOWN_THRESHOLD = 30.0
COOLDOWN_SECONDS = 60
```

The final CPU calculation must normalize usage against the CPU capacity available to the containers. A raw CPU counter is cumulative; use a rate over a time window before making a scaling decision. Container labels must be verified in the local Prometheus data before the autoscaler filters application containers.

Intended behavior:

- If average application CPU stays above the scale-up threshold for a configured evaluation window, add a replica, up to `MAX_REPLICAS`.
- If average CPU stays below the scale-down threshold for a configured evaluation window, remove a replica, but never go below `MIN_REPLICAS`.
- Enforce a cooldown between scaling actions to avoid rapid oscillation.
- Keep at least one healthy replica available and never scale below the configured minimum.
- Log each decision, metric value, old replica count, and new replica count.

The autoscaler should not be enabled until the Prometheus query has been verified and the scale command has been tested manually.

## 10. Load testing

Start with a few requests:

```powershell
curl http://localhost/api
curl http://localhost/health
```

For a basic PowerShell request loop:

```powershell
1..100 | ForEach-Object {
    Invoke-RestMethod http://localhost/api | Out-Null
}
```

For CPU-based scaling demonstrations, ordinary lightweight requests may not generate enough CPU load. A controlled load generator and/or a configurable, bounded dummy workload may be added later. Keep the workload safe for the local machine.

## 11. Suggested repository structure

```text
local-container-platform/
├── app/
│   ├── app.py
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── templates/
│   │   └── index.html
│   └── static/
│       ├── style.css
│       └── app.js
├── traefik/
│   └── traefik.yml
├── prometheus/
│   └── prometheus.yml
├── autoscaler/
│   └── autoscaler.py
├── docs/
│   ├── architecture.md
│   ├── health-checks.md
│   ├── monitoring.md
│   └── autoscaling.md
├── docker-compose.yml
└── README.md
```

Only add folders when the corresponding implementation exists. Keep configuration and code in one clear location rather than maintaining multiple Compose files without a need.

## 12. Development plan

- [x] Phase 1: Flask service, Docker containers, Traefik load balancing, container identity.
- [x] Phase 2: `/health`, Docker health checks, and Traefik backend health checks.
- [ ] Phase 3: Prometheus, cAdvisor, and Grafana monitoring.
- [ ] Phase 4: Load generation and observing metrics under load.
- [ ] Phase 5: Python autoscaler with minimum/maximum replicas, thresholds, and cooldown.
- [ ] Phase 6: Verify dynamic service discovery and scale-up/scale-down behavior.
- [ ] Phase 7: Final dashboard and documentation.
- [ ] Phase 8: Optional CI/CD.
- [ ] Phase 9: Optional AWS extension.

## 13. Acceptance checklist

- [ ] `docker compose up --build -d --scale app=3` starts three app replicas.
- [ ] `http://localhost` is the single application entry point.
- [ ] Repeated `/api` requests show different instance identities over time.
- [ ] Health checks are visible in Docker and Traefik excludes unhealthy backends.
- [ ] Prometheus targets are `UP`.
- [ ] Prometheus returns application and container resource metrics.
- [ ] Grafana connects to Prometheus and displays useful panels.
- [ ] A verified metric causes the autoscaler to scale up under sustained load.
- [ ] The autoscaler scales down after sustained low load and respects minimum/maximum replica counts.
- [ ] Logs explain scaling decisions and cooldown behavior.

## 14. Limitations and future work

This is a local learning platform, not a production orchestration system. Docker Desktop and cAdvisor host metrics can behave differently from native Linux. Resource metric labels and access should be validated in the actual environment. The Docker socket gives powerful control over the Docker engine and should not be exposed publicly.

Potential future extensions include automated tests, CI/CD, a custom platform dashboard, infrastructure as code, and an AWS deployment using appropriate cloud-native load balancing and scaling services.


prometheus queries
container_memory_usage_bytes
rate(container_cpu_usage_seconds_total[1m])
container_memory_usage_bytes shows memory for app-1, app-2, and app-3, at roughly 51 MB each.



rate(container_cpu_usage_seconds_total[1m]) shows CPU usage for all three app containers, with recent values around 0.009, 0.010, and 0.012 CPU cores.



Your Compose service label is container_label_com_docker_compose_service="app", which lets us filter for app containers rather than Grafana, Prometheus, Traefik, and cAdvisor.

Step 1 — Use these Prometheus queries
Application CPU usage (%) across the app containers:
100 *
sum(
  rate(container_cpu_usage_seconds_total{
    container_label_com_docker_compose_service="app"
  }[1m])
)


This is total CPU usage as a percentage of one CPU core. For autoscaling, I'd prefer average usage per replica, normalized against the CPU capacity available to the service. We'll implement that deliberately rather than using a misleading threshold.
Application memory usage (MB), per replica:
container_memory_usage_bytes{
  container_label_com_docker_compose_service="app"
} / 1024 / 1024


Number of running app containers reported by cAdvisor:
count(
  container_memory_usage_bytes{
    container_label_com_docker_compose_service="app"
  }
)


That last query should return 3 right now.