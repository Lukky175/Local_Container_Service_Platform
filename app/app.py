from flask import Flask, Response, g, jsonify, render_template, request
from prometheus_client import Counter, Histogram, CONTENT_TYPE_LATEST, generate_latest
import hashlib
import os
import socket
import time

app = Flask(__name__)

CONTAINER_ID = os.getenv("CONTAINER_ID") or socket.gethostname()

REQUEST_COUNT = Counter(
    "http_requests",
    "Total number of HTTP requests",
    ["method", "route", "status_code", "container"],
)
REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "Time spent serving HTTP requests",
    ["method", "route"],
)

@app.before_request
def track_request():
    g.request_started_at = time.perf_counter()

@app.after_request
def record_request_metrics(response):
    # Use the registered route rather than a raw path to keep label cardinality bounded.
    route = request.url_rule.rule if request.url_rule else "unmatched"
    REQUEST_COUNT.labels(request.method, route, str(response.status_code), CONTAINER_ID).inc()
    REQUEST_DURATION.labels(request.method, route).observe(
        time.perf_counter() - getattr(g, "request_started_at", time.perf_counter())
    )
    return response

@app.route("/")
def home():
    return render_template(
        "index.html",
        container_id=CONTAINER_ID,
        hostname=socket.gethostname(),
    )

@app.route("/api")
def api():
    return jsonify(
        {
            "service": "dummy-service",
            "container": CONTAINER_ID,
            "hostname": socket.gethostname(),
            "status": "running",
            "timestamp": time.time(),
        }
    )

@app.route("/health")
def health():
    return jsonify({"status": "healthy", "container": CONTAINER_ID}), 200

@app.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

@app.route("/work")
def work():
    # Bound CPU work to 0.05–1.0 seconds per request.
    duration = request.args.get("duration", default=0.25, type=float)
    duration = max(0.05, min(duration, 1.0))

    deadline = time.perf_counter() + duration
    data = b"local-container-platform"
    iterations = 0

    while time.perf_counter() < deadline:
        data = hashlib.sha256(data).digest()
        iterations += 1

    return jsonify(
        {
            "service": "dummy-service",
            "container": CONTAINER_ID,
            "hostname": socket.gethostname(),
            "status": "work-completed",
            "duration_seconds": duration,
            "iterations": iterations,
        }
    )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
