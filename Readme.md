# Local Container Service Platform

A local container orchestration and load-balancing platform that deploys multiple instances of a Flask-based dummy service, distributes incoming requests across service instances, monitors service health and resource utilization, and automatically scales the number of containers based on configurable metrics.

The project is being developed as a local-first DevOps project. The architecture will later be extended toward a cloud deployment on AWS.

# Run the application
For the guided local demo, open PowerShell in the project root and run:

```powershell
python run.py
```

This is the single start command. It checks Docker Compose, builds and starts the platform with three app replicas, launches the live autoscaler, and opens the dashboard at `http://127.0.0.1:8500`. Docker Desktop must already be running and the ports below must be available.

Choose Low, Medium, or High and click **Generate load** to start continuous traffic through Traefik. Click the red **Stop load** button to end it. The presets use 3, 6, or 10 workers and request starting floors of 3, 4, or 6 replicas; CPU autoscaling can then scale between 3 and 10 replicas. The dashboard shows request distribution, live Prometheus CPU and memory charts, container names, uptime, and health. Inventory refreshes every 2 seconds.

## Milestone 3: verified autoscaling and metrics

The key implementation path is load control -> Traefik -> Flask replicas -> Prometheus -> autoscaler -> Docker Compose. The autoscaler averages per-replica CPU as percent of one logical core over an 8-second rate window. It scales up after two checks above 65%, and scales down after six checks below 25%, with a two-second cooldown and a 3-10 replica bound. Load presets request starting floors of 3, 4, or 6; clicking Stop returns the floor to 3 and ends the workers.

Flask request metrics use the registered route name, HTTP method, response status, and serving container. This keeps metric labels bounded and makes server errors measurable. A request-duration histogram is exported alongside the counter; Grafana includes an error-rate panel.

Run the standard-library unit tests from the project root:

```powershell
python -m unittest discover -s tests -v
```

The tests cover scaling thresholds, consecutive checks, cooldown, replica limits, invalid scale-floor data, continuous load lifecycle, and Prometheus response mapping. They do not require a running Docker engine. The local Docker stack remains a demonstration environment, not a production security boundary.

The first five project interactions are summarized in [`output/LLM-interaction/first-five-interactions.md`](output/LLM-interaction/first-five-interactions.md) as requested by the Milestone 3 brief.

### Local service ports

| Port | Service | URL | Health reporting |
|---:|---|---|---|
| 80 | Traefik load-balanced dummy service | `http://127.0.0.1/` | Traefik checks each app's `/health`; each app has a Docker health check. |
| 8500 | Control dashboard (`run.py`) | `http://127.0.0.1:8500/` | Dashboard API: `/api/health`. |
| 3000 | Grafana | `http://127.0.0.1:3000/` | Docker health check uses `/api/health`; provisioned dashboard is named **Local Container Platform**. |
| 8080 | Traefik dashboard and metrics | `http://127.0.0.1:8080/dashboard/` | Traefik's built-in health check and Prometheus metrics endpoint. |
| 8081 | cAdvisor | `http://127.0.0.1:8081/` | Docker health check uses `/healthz`. |
| 9090 | Prometheus | `http://127.0.0.1:9090/` | Docker health check uses `/-/healthy`; scrape targets include app replicas, cAdvisor, and Traefik. |

These ports are bound to `127.0.0.1` and are intended for local demonstration. A fresh Grafana volume starts with `admin` / `admin` and asks you to change the password; an existing `grafana-data` volume keeps its current credentials. The volume preserves the dashboard and Grafana settings.

Press `Ctrl+C` in the `run.py` terminal to stop the autoscaler and Compose services. The Grafana named volume is preserved. Add `--no-browser` to keep the dashboard from opening automatically, or `--leave-stack` to keep Docker services running after the dashboard exits.

The lower-level Compose commands remain available when needed (monitoring ports and health checks are defined in Compose):

```powershell
docker compose up --build -d --scale app=3
docker compose down
```

---

## 1. Problem Statement

> Develop a platform that deploys multiple instances of a dummy service across local containers and distributes requests using a load-balancing strategy. Students can additionally implement service health checking and automatic scaling as advanced features.

This project implements the core requirement and extends it with:

* Dynamic container discovery
* Service health checking
* Resource monitoring
* Metric-based automatic scaling
* Monitoring dashboards
* Load testing
* Container-level visibility
* Automation
* Documentation and architecture diagrams

---

## 2. Project Objective

The objective is to understand how modern container-based platforms handle:

1. Containerized application deployment
2. Multiple service instances
3. Reverse proxying and load balancing
4. Service discovery
5. Health checking
6. Resource monitoring
7. Automatic scaling
8. Fault handling
9. Infrastructure automation

The project will initially run completely locally using Docker Desktop and will later be extended toward AWS.

---

## 3. High-Level Architecture


                         Client
                           |
                           v
                  +------------------+
                  |     Traefik      |
                  | Reverse Proxy    |
                  | Load Balancer    |
                  +--------+---------+
                           |
                    Docker Network
                           |
          +----------------+----------------+
          |                |                |
          v                v                v
      +---------+      +---------+      +---------+
      | cont-1  |      | cont-2  |      | cont-3  |
      | Flask   |      | Flask   |      | Flask   |
      +---------+      +---------+      +---------+
          |                |                |
          +----------------+----------------+
                           |
                           v
                     Metrics Layer
                           |
              +------------+------------+
              |                         |
              v                         v
         Prometheus                  Grafana
              |
              v
       +--------------+
       |  Autoscaler  |
       |    Python    |
       +------+-------+
              |
              v
         Docker Engine
              |
        +-----+-----+
        |           |
     SCALE UP    SCALE DOWN


---

## 4. Technology Stack

### Application

* Python
* Flask
* HTML
* CSS
* JavaScript

The Flask application acts as the dummy service.

Each instance will expose information identifying the container serving the request.

Example:


{
  "service": "dummy-service",
  "container": "cont-2",
  "hostname": "7f83c12a",
  "status": "running"
}


### Containerization

* Docker
* Docker Desktop
* Docker Compose

Docker will be used to build and run isolated service instances.

### Reverse Proxy and Load Balancing

* Traefik

Traefik will act as the entry point to the platform and dynamically discover Docker services.

The Docker provider allows Traefik to watch the Docker environment and dynamically update routing when containers or services change.

### Monitoring

* Prometheus
* Grafana

Prometheus scrapes the Flask replicas, cAdvisor, and Traefik; Grafana visualizes request throughput, CPU, memory, backend health, replica count, latency, and Flask server errors.

### Autoscaling

A custom Python autoscaler will:

1. Read service/resource metrics
2. Compare metrics against configured thresholds
3. Determine the desired replica count
4. Request scaling through Docker
5. Enforce minimum and maximum replica limits
6. Apply cooldown periods to avoid rapid scaling oscillations

### Load Testing

Traffic will be generated using tools such as:

* curl
* Python HTTP scripts
* ApacheBench / similar benchmarking tools

---

# 5. Core Features

## 5.1 Multiple Service Instances

The platform will run multiple instances of the Flask service.

Initial configuration:


Minimum instances: 3


Example:


cont-1
cont-2
cont-3


Each container will expose its identity through the application response.

---

## 5.2 Load Balancing

Traefik will distribute incoming requests among available service instances.

For example:


Request 1 → cont-1
Request 2 → cont-2
Request 3 → cont-3
Request 4 → cont-1
Request 5 → cont-2


The behavior will be demonstrated through the service response.

---

## 5.3 Service Health Checking

The Flask application will provide:


/health


Example:


{
  "status": "healthy",
  "container": "cont-2"
}


Health checks will be used to identify unavailable or unhealthy service instances.

Unhealthy instances should not receive normal application traffic.

---

## 5.4 Metrics

The platform collects and derives:

* CPU utilization
* Memory utilization
* Request count
* Request rate
* Response latency
* Number of active instances
* Healthy instances
* Unhealthy instances

CPU utilization will initially be used as the primary autoscaling metric.

---

# 6. Automatic Scaling

The autoscaler will dynamically adjust the number of service instances.

Example configuration:


MIN_REPLICAS = 3
MAX_REPLICAS = 10

SCALE_UP_THRESHOLD = 65%
SCALE_DOWN_THRESHOLD = 25%


Example:


CPU = 35%
3 replicas
      ↓
No scaling


High load:


CPU = 78%
3 replicas
      ↓
Scale up
      ↓
4 replicas


Continued high load:


CPU = 82%
4 replicas
      ↓
Scale up
      ↓
5 replicas


Traffic decreases:


CPU = 25%
5 replicas
      ↓
Scale down
      ↓
4 replicas


The live policy checks CPU every second, requires two consecutive high readings to add one replica, and requires six consecutive low readings to remove one. A two-second cooldown separates scaling actions. The floor follows the active load preset and returns to three when load stops; the maximum is ten replicas.

---

# 7. Container Identity

Every application instance will receive a unique container identifier.

Examples:


cont-1
cont-2
cont-3
cont-4


This allows the load-balancing behavior to be directly observed.

Example:


{
  "container": "cont-4",
  "message": "Request served successfully"
}


The identifier will be provided through configuration/environment variables rather than being hard-coded into the application.

---

# 8. Platform Dashboard

The local dashboard provides a high-level view of the platform and displays:

* Current replica count
* Healthy containers
* Unhealthy containers
* CPU utilization
* Memory utilization
* Request rate
* Response latency
* Autoscaler state
* Individual container status

Prometheus and Grafana provide the historical metrics views. Scaling decisions and load state are visible in the dashboard.

---

# 9. Implementation Status

The local milestones are implemented: Flask service replicas, Traefik load balancing and health checks, Prometheus and Grafana monitoring, continuous preset-based load generation, an interactive control dashboard, and CPU-based Docker Compose autoscaling. The autoscaling policy and key control-plane behaviors have unit tests.

## Future work: CI/CD


Developer
   |
   v
GitHub
   |
   v
CI Pipeline
   |
   +-- Tests
   +-- Build Docker Image
   +-- Validation
   |
   v
Local Deployment


---

## Future work: AWS Extension

After the local platform is stable, the architecture will be evaluated for cloud deployment.

Potential AWS technologies:

* EC2
* ECR
* VPC
* Security Groups
* Load Balancer
* CloudWatch
* Auto Scaling
* Terraform
* GitHub Actions

The exact AWS architecture will be decided after the local implementation is complete.

---

# 10. Repository Structure

Initial structure:


local-container-platform/
│
├── app/
│   ├── app.py
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── templates/
│   │   └── index.html
│   └── static/
│       ├── style.css
│       └── app.js
│
├── traefik/
│   └── traefik.yml
│
├── docker-compose.yml
│
├── README.md
│
└── docs/
    ├── architecture.md
    ├── load-balancing.md
    ├── health-checks.md
    ├── monitoring.md
    └── autoscaling.md


Later:


local-container-platform/
│
├── app/
├── traefik/
├── autoscaler/
├── monitoring/
│   ├── prometheus/
│   └── grafana/
│
├── load-generator/
├── dashboard/
├── docs/
├── docker-compose.yml
├── docker-compose.monitoring.yml
└── README.md


---

# 11. Expected Final Demonstration

The final demonstration should show the following sequence.

### Step 1 — Start platform


3 containers


### Step 2 — Send requests


Request → cont-1
Request → cont-2
Request → cont-3


### Step 3 — Break a container


cont-2 → unhealthy


Traffic should continue through healthy instances.

### Step 4 — Generate heavy traffic


CPU increases
      ↓
Autoscaler detects threshold
      ↓
3 → 4 containers


### Step 5 — Continue load


4 → 5 containers


### Step 6 — Reduce traffic


CPU decreases
      ↓
Autoscaler scales down
      ↓
5 → 4 → 3


### Step 7 — Observe everything

Grafana/custom dashboard shows:


Instances
Health
CPU
Memory
Requests
Latency
Scaling events


---

# 12. Learning Outcomes

This project is intended to provide practical understanding of:

* Docker
* Container networking
* Docker Compose
* Reverse proxies
* Load balancing
* Service discovery
* Health checks
* Monitoring
* Prometheus
* Grafana
* Autoscaling
* Docker API
* Infrastructure automation
* CI/CD
* Cloud architecture

---

# 13. Local Development Environment

The initial implementation will run on:


Windows
   ↓
Docker Desktop
   ↓
Linux containers


The project will remain local during the initial development phases.

A cloud deployment will be considered only after the local platform is functional and tested.

---

# 14. Future Direction

The local platform is intentionally designed as a learning foundation.

The final architecture may evolve toward:


Local Docker Platform
        ↓
Monitoring
        ↓
Autoscaling
        ↓
CI/CD
        ↓
AWS
        ↓
Infrastructure as Code


The objective is not only to satisfy the original assignment but to understand how the individual components of a container platform fit together.

---

# 15. Control dashboard and implementation learnings

The control dashboard and single `run.py` entry point show Compose inventory, app replica count, health, and uptime. Low, medium, or high load sends concurrent `/work` requests through Traefik and groups responses by the serving replica. A run continues until the presenter clicks Stop.

Implementation decisions and learnings:

* Docker Compose scaling is requested at startup with `--scale app=3`; the app service definition itself remains reusable for replicas.
* Container names and start times are runtime state, so `run.py` reads them from Docker on refresh instead of maintaining a static list.
* Load intensity is selected from fixed server-side presets. Worker count and CPU work are bounded, runs continue until stopped, and overlapping runs are rejected.
* The dashboard is served locally by Python's standard-library HTTP server. The Flask app containers do not need Docker socket access just to display inventory.
* Response identities make request distribution visible. Docker and Traefik health checks report backend readiness; they do not by themselves restart or replace an unhealthy container.
* The autoscaler starts in live mode with the demo. Its decision logic is separated into a testable policy function and bounded by the requested floor and configured replica limits.

This is a local learning demo. Docker Desktop, cAdvisor metrics, and host port availability remain environment constraints; it is not a production access-control or orchestration system.
