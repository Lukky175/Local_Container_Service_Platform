# Research: Local Container Service Platform with Load Balancing

## 1. Introduction

Before implementing the Local Container Service Platform with Load Balancing, I studied different ways of deploying and exposing web applications on a server. The main purpose of this research was to understand how requests travel from a client to an application, how ports are exposed, how NGINX can act as a reverse proxy and load balancer, and how Docker changes the networking model.

The research compares three major deployment approaches:

1. **Application directly exposed on the server**
2. **Application behind NGINX**
3. **Applications running in Docker containers behind NGINX**

I also studied how multiple applications can be routed using domains/subdomains, how Docker port mapping differs from internal container networking, and how load balancing can be introduced when multiple instances of an application are running.

---

# 2. Basic Concepts Studied

Before comparing architectures, it is important to understand a few basic concepts.

## 2.1 Client

The client is usually a browser, mobile application, API client, or another service that sends an HTTP/HTTPS request.

Example:


https://app.example.com


The browser sends a request to the server associated with this domain.

---

## 2.2 IP Address

A domain name ultimately needs to resolve to an IP address.

For example:


app.example.com
        |
        v
203.0.113.10


DNS is responsible for resolving the domain name to an IP address.

DNS does not normally decide which application process receives the request. That decision is made later by the server, reverse proxy, load balancer, or other networking component.

---

## 2.3 Port

A port identifies a network service on a machine.

Common examples:


HTTP   -> 80
HTTPS  -> 443
SSH    -> 22


An application can also listen on another port.

For example:


Flask -> 8000
Node.js -> 8080


A server can have multiple applications listening on different ports.

---

## 2.4 Security Group

When deploying an application on AWS EC2, the Security Group controls which inbound network traffic is allowed to reach the instance.

For example:


Inbound:
22   -> SSH
80   -> HTTP
443  -> HTTPS


If an application is directly exposed on port 8000, then port 8000 may also need to be allowed by the Security Group.

A Security Group does not route the request to a particular application. It acts as a network-level access control mechanism.

---

# 3. Method 1: Application Directly Exposed Without NGINX

The simplest deployment is to run the application directly on the server.

For example, suppose a Flask application listens on port 8000:


Flask Application
       |
       v
    :8000
       |
       v
     EC2


The Security Group could contain:


TCP 8000 -> 0.0.0.0/0


A user could then access:


http://EC2_PUBLIC_IP:8000


## 3.1 Request Flow

The traffic flow is:


Browser
   |
   | HTTP :8000
   v
Internet
   |
   v
AWS Security Group
   |
   v
EC2 :8000
   |
   v
Flask Application


There is no reverse proxy between the client and Flask.

---

## 3.2 Advantages

- Very simple to configure.
- Easy to understand for development.
- No additional reverse proxy is required.
- Useful for testing an application quickly.

---

## 3.3 Disadvantages

### 1. Application port is publicly exposed

The user has to access:


EC2_IP:8000


instead of a normal HTTP/HTTPS endpoint.

### 2. Multiple applications become harder to manage

Suppose the server contains:


Flask -> 8000
Node -> 8080
Java -> 9000


The client needs to know the different ports.


EC2_IP:8000
EC2_IP:8080
EC2_IP:9000


### 3. No central reverse proxy

There is no single component handling:

- Domain-based routing
- TLS termination
- Reverse proxying
- Load balancing
- Centralized access control
- Static content handling

### 4. Scaling becomes harder

If several instances of the same application are running, another component is needed to distribute requests between them.

---

# 4. Method 2: Application Behind NGINX

The next approach is to place NGINX in front of the application.

Suppose Flask continues to run on port 8000.

Instead of exposing port 8000 publicly:


Internet
   |
   v
EC2 :8000
   |
   v
Flask


we use:


Internet
   |
   v
NGINX :80
   |
   v
Flask :8000


The Flask application is still running on port 8000, but users access NGINX on port 80.

---

# 5. Reverse Proxy Concept

NGINX acts as a reverse proxy.

The client thinks it is communicating with the web server:


Client -> NGINX


NGINX then communicates with the backend application:


NGINX -> Flask


The complete flow is:


Client
   |
   | HTTP :80
   v
EC2
   |
   v
NGINX :80
   |
   | proxy_pass
   v
Flask :8000


The client does not directly connect to Flask.

---

# 6. Domain-Based Routing with NGINX

One of the major benefits of NGINX is that multiple applications can be accessed through domains or subdomains.

Suppose there are two applications:


Application 1 -> Flask -> 8000
Application 2 -> Node  -> 8080


The desired URLs are:


https://example.com
https://app.example.com


NGINX can route requests based on the hostname.

Conceptually:


example.com
     |
     v
   NGINX
     |
     v
Flask :8000


and:


app.example.com
       |
       v
     NGINX
       |
       v
Node :8080


---

# 7. How Host-Based Routing Works

When a browser requests:


http://app.example.com


the HTTP request contains a Host header similar to:


Host: app.example.com


NGINX examines this information and selects the appropriate server block.

Conceptual configuration:


server {
    listen 80;
    server_name example.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
    }
}


Another application:


server {
    listen 80;
    server_name app.example.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
    }
}


Therefore:


example.com
     |
     v
NGINX :80
     |
     v
127.0.0.1:8000


while:


app.example.com
     |
     v
NGINX :80
     |
     v
127.0.0.1:8080


---

# 8. Security Group Improvement

Without NGINX:


22
8000
8080


may need to be accessible.

With NGINX:


22
80
443


are normally the externally accessible ports.

The application ports can remain internal to the server.

For example:


Internet
   |
   v
80 / 443
   |
   v
NGINX
   |
   +----> 8000
   |
   +----> 8080


This creates a cleaner security boundary.

The application ports do not need to be directly reachable from the Internet.

---

# 9. NGINX as a Load Balancer

NGINX is not limited to routing between different applications.

It can also distribute traffic between multiple instances of the same application.

Suppose three Flask instances are running:


Flask-1 -> 8000
Flask-2 -> 8001
Flask-3 -> 8002


NGINX can sit in front:


                 +----> Flask-1 :8000
                 |
Client -> NGINX -+----> Flask-2 :8001
                 |
                 +----> Flask-3 :8002


NGINX can distribute requests between these backend servers.

This is load balancing.

---

# 10. Why Load Balancing Is Useful

If one application instance receives every request:


1000 requests
      |
      v
  Application


it can become overloaded.

With multiple instances:


             +--> App 1
             |
Requests --> NGINX --> App 2
             |
             +--> App 3


the traffic can be distributed.

This can improve:

- Capacity
- Availability
- Resource utilization
- Fault tolerance

The exact behavior depends on the load-balancing algorithm and application design.

---

# 11. Method 3: NGINX + Docker

The next stage is containerization.

Instead of running applications directly on the EC2 host:


EC2
 |
 +-- Flask process
 +-- Node process


the applications are packaged into containers:


EC2
 |
 +-- Docker
      |
      +-- Flask Container
      |
      +-- Node Container


NGINX can also be containerized.

A common architecture is:


                     Internet
                        |
                     :80/:443
                        |
                        v
                 NGINX Container
                        |
                 Docker Network
                  /           \
                 /             \
                v               v
       Flask Container     Node Container
            :8000              :8080


---

# 12. Docker Image vs Container

A Docker image is a packaged template containing things such as:

- Application code
- Runtime
- Dependencies
- Required filesystem content
- Configuration defaults

Example:


my-flask-app:latest


A container is a running instance of that image.


Image
  |
  | docker run
  v
Container


Multiple containers can be created from the same image.


                 my-flask-app image
                       |
              +--------+--------+
              |        |        |
              v        v        v
           App-1    App-2    App-3


This is useful for scaling.

---

# 13. Docker Port Mapping

Suppose Flask listens on port 8000 inside the container.

We can run:


docker run -d -p 8000:8000 my-flask-app


The syntax is:


HOST_PORT:CONTAINER_PORT


Therefore:


8000:8000


means:


EC2 :8000
    |
    v
Container :8000


The application is reachable through the host's port 8000.

---

# 14. Important Difference Between Container Port and Host Port

A container has its own network namespace.

Therefore:


Container :8000


does not automatically mean:


EC2 :8000


Port publishing connects them.

For example:


-p 9000:8000


means:


EC2 :9000
    |
    v
Container :8000


The application can still listen on 8000 internally.

The externally published port can be different.

---

# 15. NGINX + Docker Using Published Ports

One possible architecture is:


Internet
   |
   v
EC2 :80
   |
   v
NGINX
   |
   v
EC2 :8000
   |
   v
Docker
   |
   v
Flask Container :8000


The Docker command might be:


docker run -d -p 8000:8000 my-flask-app


NGINX can then proxy to:


http://127.0.0.1:8000


This approach works.

However, there is another approach that is often cleaner for containerized deployments.

---

# 16. Docker Internal Networking

Docker can create a private network for containers.

For example:


docker network create app-network


Then:


app-network
    |
    +-- nginx
    |
    +-- flask-app
    |
    +-- node-app


Containers attached to the same network can communicate with each other.

Docker provides internal name resolution, so a container can generally communicate with another using its container/service name.

For example:


flask-app:8000


rather than manually finding its container IP.

---

# 17. NGINX Container Communicating with Flask Container

Suppose:


NGINX Container
Flask Container


are both connected to:


app-network


NGINX can proxy to:


http://flask-app:8000


The flow becomes:


Internet
    |
    v
EC2 :80
    |
    v
NGINX Container
    |
    | Docker network
    v
Flask Container :8000


The Flask port does not have to be published to the public EC2 interface.

This is an important advantage of container networking.

---

# 18. `ports` vs `expose` in Docker Compose

A Docker Compose configuration may contain:


services:

  nginx:
    image: nginx
    ports:
      - "80:80"

  flask:
    image: my-flask-app
    expose:
      - "8000"


The important difference is:

### `ports`

Publishes a container port to the host.


Host :80
   |
   v
Container :80


### `expose`

Documents/makes the application port available for internal container networking but does not publish it as a public host port.

The actual container-to-container connectivity comes from the Docker network.

---

# 19. A Better Containerized Architecture

A cleaner design is:


                         Internet
                            |
                         HTTP/HTTPS
                            |
                       EC2 :80/:443
                            |
                            v
                    +---------------+
                    | NGINX         |
                    | Container     |
                    +-------+-------+
                            |
                     Docker Network
                    /       |       \
                   /        |        \
                  v         v         v
             Flask-1    Flask-2    Flask-3
               :8000      :8000      :8000


Only NGINX needs to publish the public HTTP/HTTPS ports.

The backend containers communicate through the private Docker network.

---

# 20. Docker Networking and Container Names

Suppose Docker has:


nginx
flask-app
redis


all connected to:


app-network


Then NGINX can use:


flask-app:8000


and the application can use:


redis:6379


instead of hard-coding IP addresses.

This is important because container IP addresses can change when containers are recreated.

Container/service names provide a more stable way to address services.

---

# 21. Very Important: `localhost` in Docker

One of the common mistakes in Docker networking is misunderstanding `localhost`.

Suppose NGINX is running inside a container:


NGINX Container


Inside that container:


localhost


means:


NGINX Container itself


It does not mean the Flask container.

Therefore this can be incorrect:


proxy_pass http://localhost:8000;


if Flask is in a separate container.

Instead, when both are on the same Docker network:


proxy_pass http://flask-app:8000;


is appropriate.

The conceptual distinction is:


localhost
    -> this container

flask-app
    -> another container/service


---

# 22. Full Request Flow: NGINX + Docker

Consider:


https://app.example.com


The request travels approximately like this:


1. Browser
      |
      v
2. DNS
      |
      v
3. EC2 Public IP
      |
      v
4. AWS Security Group
      |
      v
5. EC2 :443
      |
      v
6. NGINX Container
      |
      v
7. Docker Network
      |
      v
8. Backend Container :8080
      |
      v
9. Application


The response follows the reverse path.

---

# 23. Domain Routing vs Path Routing

NGINX can route traffic in multiple ways.

## Host-Based Routing

Different domains/subdomains point to different applications.


example.com
     |
     +--> App 1

app.example.com
     |
     +--> App 2


This is useful for microservices or multiple applications.

---

## Path-Based Routing

A single domain can be divided using URL paths.

For example:


example.com/api
example.com/admin
example.com/users


NGINX can route them differently:


example.com/api
       |
       v
API Container

example.com/admin
       |
       v
Admin Container


Conceptually:


location /api/ {
    proxy_pass http://api-service:8000;
}

location /admin/ {
    proxy_pass http://admin-service:8080;
}


Therefore:


Host-Based Routing:
app.example.com -> App A
api.example.com -> App B


versus:


Path-Based Routing:
example.com/app -> App A
example.com/api -> App B


---

# 24. Traffic Comparison

## Without NGINX


Client
  |
  +----> :8000 -> Application A
  |
  +----> :8080 -> Application B


Traffic directly reaches application ports.

---

## With NGINX


Client
  |
  v
NGINX :80/:443
  |
  +----> :8000 -> Application A
  |
  +----> :8080 -> Application B


NGINX becomes the central entry point.

---

## With NGINX + Docker


Client
  |
  v
NGINX :80/:443
  |
  v
Docker Network
  |
  +----> app-a:8000
  |
  +----> app-b:8080
  |
  +----> app-c:8000


The backend services are isolated inside the Docker networking environment.

---

# 25. Port Exposure Comparison

| Architecture | Public Ports | Backend Ports | Routing |
|---|---|---|---|
| Direct application | 8000, 8080, etc. | Public | Client connects directly |
| NGINX + applications | 80, 443 | 8000, 8080 internally | NGINX |
| NGINX + Docker | 80, 443 | Container ports | NGINX + Docker network |

The exact configuration depends on the deployment requirements, but this illustrates the general design.

---

# 26. Load Balancing with Docker

Docker makes it easy to run multiple copies of an application.

For example:


Flask Image
    |
    +-- flask-1 :8000
    +-- flask-2 :8000
    +-- flask-3 :8000


NGINX can have an upstream group conceptually like:


upstream flask_backend {
    server flask-1:8000;
    server flask-2:8000;
    server flask-3:8000;
}


Then:


location / {
    proxy_pass http://flask_backend;
}


The architecture becomes:


                       Client
                          |
                          v
                       NGINX
                          |
               +----------+----------+
               |          |          |
               v          v          v
            Flask-1    Flask-2    Flask-3
             :8000      :8000      :8000


This is the core idea behind the Local Container Service Platform with Load Balancing.

---

# 27. Load Balancing Algorithms

NGINX can use different approaches for distributing traffic.

A basic approach is round robin:


Request 1 -> App 1
Request 2 -> App 2
Request 3 -> App 3
Request 4 -> App 1


Other strategies can consider factors such as:

- Number of active connections
- Client IP
- Server weights
- Backend availability

The correct strategy depends on the application workload.

---

# 28. Health and Availability

A load balancer is useful only if it can avoid sending traffic to an unavailable backend.

Conceptually:


             NGINX
            /     \
           /       \
      App 1       App 2
      healthy     unhealthy


Traffic should continue to healthy backends according to the configured behavior.

For production-grade systems, health checking and failure handling become important parts of the architecture.

---

# 29. NGINX and HTTPS

NGINX can also terminate TLS.

Instead of every backend application handling HTTPS:


Client
   |
 HTTPS
   v
NGINX
   |
 HTTP
   v
Backend


NGINX can handle the TLS certificate and encrypted connection.

This is commonly called:

**TLS termination** or **SSL termination**.

The backend can then receive the proxied request over the private network.

A production architecture may look like:


Internet
    |
 HTTPS :443
    |
    v
  NGINX
    |
    | HTTP/private network
    v
Backend Containers


Depending on security requirements, encryption can also be maintained between NGINX and backend services.

---

# 30. Static Files

NGINX can also serve static files directly.

For example:


HTML
CSS
JavaScript
Images


Instead of sending every static file request to Flask:


Browser
   |
   v
NGINX
   |
   +----> static files
   |
   +----> Flask for dynamic requests


This can reduce unnecessary load on the application server.

---

# 31. NGINX as a Single Entry Point

One of the main architectural benefits of NGINX is creating a single entry point.

Instead of:


Internet
 |
 +--> App 1
 +--> App 2
 +--> App 3
 +--> App 4


we can have:


Internet
    |
    v
  NGINX
    |
    +--> App 1
    +--> App 2
    +--> App 3
    +--> App 4


This gives us a centralized place for:

- Routing
- TLS
- Access control
- Logging
- Rate limiting
- Load balancing
- Reverse proxy configuration

---

# 32. Important Difference: NGINX Does Not Replace Docker

NGINX and Docker solve different problems.

Docker primarily provides:

- Application packaging
- Process isolation
- Reproducible environments
- Container networking
- Easy deployment
- Scaling of container instances

NGINX primarily provides:

- HTTP/HTTPS handling
- Reverse proxying
- Routing
- Load balancing
- TLS termination
- Static file serving

They complement each other.


Docker = How applications are packaged and run

NGINX = How HTTP traffic is handled and routed


---

# 33. Important Difference: NGINX Does Not Replace DNS

DNS:


app.example.com
       |
       v
EC2 Public IP


NGINX:


EC2 Public IP
       |
       v
NGINX
       |
       v
Correct application


Therefore:


DNS -> Finds the server

NGINX -> Routes the HTTP request


---

# 34. Important Difference: Security Group Does Not Replace NGINX

Security Group:


Should this network traffic be allowed to reach the EC2 instance?


NGINX:


Once the traffic reaches the server,
which application should receive the HTTP request?


For example:


Internet
   |
   v
AWS Security Group
   |
   | allowed 443
   v
NGINX
   |
   v
Flask


They operate at different levels.

---

# 35. Final Architecture for the Project

Based on this research, a suitable architecture for the Local Container Service Platform is:


                           INTERNET
                              |
                              v
                    AWS / Local Host Port
                           :80
                              |
                              v
                    +----------------+
                    |     NGINX      |
                    | Reverse Proxy  |
                    +-------+--------+
                            |
                     Docker Network
                            |
            +---------------+---------------+
            |               |               |
            v               v               v
       Container 1     Container 2     Container 3
       Application     Application     Application
          :8000           :8000           :8000
            |               |               |
            +---------------+---------------+
                            |
                            v
                      Load Balancing


Monitoring can be added separately:


                 Application Containers
                          |
                          v
                    Metrics Exporter
                          |
                          v
                     Prometheus
                          |
                          v
                       Grafana


The platform can therefore combine:

- Docker for containerization
- NGINX/Traefik for reverse proxying and routing
- Load balancing for distributing requests
- Prometheus for metrics
- Grafana for visualization

---

# 36. Key Findings from the Research

The main conclusions from the research are:

### Finding 1

An application can be directly exposed through its application port, but this exposes the application directly to clients and makes multi-application routing less convenient.

### Finding 2

NGINX can act as a reverse proxy and provide a single public entry point.

### Finding 3

NGINX can route requests based on hostname:


app1.example.com -> App 1
app2.example.com -> App 2


or URL path:


example.com/app1 -> App 1
example.com/app2 -> App 2


### Finding 4

Using NGINX allows backend application ports such as 8000 and 8080 to remain private instead of exposing them directly to the Internet.

### Finding 5

Docker introduces an additional networking layer. A container port is different from a host port.


-p HOST_PORT:CONTAINER_PORT


### Finding 6

Containers connected to the same Docker network can communicate using service/container names.


flask-app:8000


is preferable to relying on dynamically changing container IP addresses.

### Finding 7

NGINX can communicate directly with backend containers through a Docker network without necessarily publishing every backend port to the host.

### Finding 8

Multiple containers running the same application can be placed behind NGINX to distribute traffic and provide a basic load-balancing architecture.

### Finding 9

NGINX and Docker solve different problems and work well together.


Docker
    -> Runs and isolates applications

NGINX
    -> Handles and routes HTTP traffic


### Finding 10

The final architecture provides a cleaner separation of responsibilities:


DNS
  -> Domain resolution

AWS Security Group
  -> Network access control

NGINX
  -> HTTP routing / reverse proxy / load balancing

Docker
  -> Application isolation and networking

Application Containers
  -> Business logic

Prometheus
  -> Metrics collection

Grafana
  -> Metrics visualization


---

# 37. Interview-Oriented Mental Model

The most important request flow to remember is:


User
 |
 | HTTPS
 v
DNS
 |
 | resolves domain
 v
Server / EC2 Public IP
 |
 | Security Group
 v
NGINX :80/:443
 |
 | Reverse Proxy
 v
Docker Network
 |
 +----> Container A :8000
 |
 +----> Container B :8000
 |
 +----> Container C :8000


If asked in an interview:

**"Why use NGINX in front of Docker containers?"**

A concise explanation is:

> NGINX provides a centralized entry point for HTTP/HTTPS traffic and can act as a reverse proxy and load balancer. The backend applications can run in isolated Docker containers on a private Docker network, while only NGINX exposes ports 80 and 443 to external clients. NGINX can route requests to the appropriate container based on hostname or URL path and can distribute traffic across multiple instances of the same service.

---

# 38. Summary Comparison

| Feature | Direct Application | NGINX + Application | NGINX + Docker |
|---|---|---|---|
| Application directly exposed | Yes | Usually no | Usually no |
| Reverse proxy | No | Yes | Yes |
| Domain-based routing | Limited/manual | Yes | Yes |
| Path-based routing | No central router | Yes | Yes |
| Central HTTP entry point | No | Yes | Yes |
| Container isolation | No | No | Yes |
| Internal service networking | OS-level | OS-level | Docker network |
| Easy replication | Limited | Limited | High |
| Load balancing | Not by itself | Yes | Yes |
| TLS termination | Application-dependent | NGINX | NGINX |
| Public backend ports required | Usually | Usually no | Usually no |
| Service-name networking | No | No | Yes |
| Monitoring integration | Manual | Possible | Easy to integrate |
| Suitable for container platform | Basic | Better | Strong fit |

---

# 39. Final Understanding

The evolution can be viewed as:


STAGE 1
Direct Application
-------------------

Internet
   |
   v
EC2:8000
   |
   v
Flask


STAGE 2
Reverse Proxy
-------------

Internet
   |
   v
NGINX:80/443
   |
   v
Flask:8000


STAGE 3
Containerized Reverse Proxy
---------------------------

Internet
   |
   v
NGINX:80/443
   |
   v
Docker Network
   |
   +--> Flask Container
   |
   +--> Flask Container
   |
   +--> Flask Container


STAGE 4
Containerized Platform + Monitoring
------------------------------------

Internet
   |
   v
NGINX / Load Balancer
   |
   +--> Application Container 1
   +--> Application Container 2
   +--> Application Container 3
                |
                v
           Metrics
                |
                v
            Prometheus
                |
                v
             Grafana


This progression was the basis for selecting a containerized architecture with a reverse proxy/load-balancing layer for the Local Container Service Platform project.
