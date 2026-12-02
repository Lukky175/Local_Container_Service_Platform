"""Start the local container platform and its presenter-friendly control panel.

Run from the project root with: python run.py
The control panel itself uses only Python's standard library.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
APP_ROOT = PROJECT_ROOT / "app"
SERVICE_URL = "http://127.0.0.1"
DASHBOARD_URL = "http://127.0.0.1:8500"
PROMETHEUS_URL = "http://127.0.0.1:9090"
DESIRED_REPLICAS = 3
AUTOSCALER_PROCESS: subprocess.Popen | None = None
CONTROL_FILE = Path(tempfile.gettempdir()) / "local-container-platform-scaling.json"

LOAD_PRESETS = {
    "low": {"label": "Low", "workers": 3, "work_seconds": 0.20, "replica_floor": 3},
    "medium": {"label": "Medium", "workers": 6, "work_seconds": 0.45, "replica_floor": 4},
    "high": {"label": "High", "workers": 10, "work_seconds": 0.75, "replica_floor": 6},
}
LOCAL_HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def set_replica_floor(replicas: int, reason: str) -> None:
    """Tell the autoscaler the temporary floor for the current load preset."""
    payload = {
        "replica_floor": max(3, min(10, int(replicas))),
        "reason": reason,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    temporary = CONTROL_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    temporary.replace(CONTROL_FILE)


def control_state() -> dict:
    try:
        payload = json.loads(CONTROL_FILE.read_text(encoding="utf-8"))
        floor = int(payload.get("replica_floor", DESIRED_REPLICAS))
        return {"replica_floor": max(3, min(10, floor))}
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {"replica_floor": DESIRED_REPLICAS}


def query_prometheus(query: str) -> list[dict]:
    url = f"{PROMETHEUS_URL}/api/v1/query?{urllib.parse.urlencode({'query': query})}"
    with LOCAL_HTTP.open(url, timeout=2.5) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if payload.get("status") != "success":
        raise RuntimeError(payload.get("error", "Prometheus query failed."))
    return payload.get("data", {}).get("result", [])


def metric_series(query: str, label: str = "name") -> list[dict]:
    return [
        {"name": item.get("metric", {}).get(label) or item.get("metric", {}).get("id", "container"),
         "value": float(item["value"][1])}
        for item in query_prometheus(query)
    ]


def metrics_snapshot() -> dict:
    """Return live per-container CPU/memory and Traefik request telemetry."""
    app_label = 'container_label_com_docker_compose_service="app"'
    cpu = metric_series(
        f"100 * sum by (name) (rate(container_cpu_usage_seconds_total{{{app_label},cpu=\"total\"}}[15s]))"
    )
    memory = metric_series(
        f"container_memory_working_set_bytes{{{app_label}}} / 1024 / 1024"
    )
    request_rate = query_prometheus(
        'sum(rate(traefik_service_requests_total{service=~".*app.*"}[15s]))'
    )
    backend_health = query_prometheus(
        'min(traefik_service_server_up{service=~".*app.*"})'
    )
    return {
        "ok": True,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cpu_percent_per_core": cpu,
        "memory_megabytes": memory,
        "request_rate": float(request_rate[0]["value"][1]) if request_rate else 0.0,
        "healthy_backends": int(float(backend_health[0]["value"][1])) if backend_health else 0,
    }


def run_cli(arguments: list[str], timeout: int = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *arguments],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def format_uptime(seconds: float) -> str:
    total = max(0, int(seconds))
    days, remainder = divmod(total, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    if days:
        return f"{days}d {hours:02}:{minutes:02}:{seconds:02}"
    if hours:
        return f"{hours}h {minutes:02}:{seconds:02}"
    if minutes:
        return f"{minutes}m {seconds:02}s"
    return f"{seconds}s"


def platform_snapshot() -> dict:
    """Read the current Compose containers without granting containers Docker access."""
    listed = run_cli(["compose", "ps", "--all", "--quiet"], timeout=6)
    if listed.returncode != 0:
        message = listed.stderr.strip() or "Docker Compose could not list the project containers."
        raise RuntimeError(message)

    container_ids = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
    inspected = []
    if container_ids:
        result = run_cli(["inspect", *container_ids], timeout=6)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "Docker could not inspect the project containers.")
        inspected = json.loads(result.stdout)

    now = datetime.now(timezone.utc)
    containers = []
    for item in inspected:
        state = item.get("State", {})
        labels = item.get("Config", {}).get("Labels") or {}
        started_raw = state.get("StartedAt")
        started_at = None
        uptime_seconds = None
        if started_raw and not started_raw.startswith("0001-01-01"):
            try:
                started_at = datetime.fromisoformat(started_raw.replace("Z", "+00:00"))
                uptime_seconds = max(0, (now - started_at).total_seconds())
            except ValueError:
                started_at = None

        health = (state.get("Health") or {}).get("Status", "not configured")
        containers.append(
            {
                "id": item.get("Id", "")[:12],
                "name": item.get("Name", "").lstrip("/"),
                "service": labels.get("com.docker.compose.service", "unknown"),
                "state": state.get("Status", "unknown"),
                "health": health,
                "started_at": started_at.isoformat() if started_at else None,
                "uptime_seconds": uptime_seconds,
                "uptime": format_uptime(uptime_seconds) if uptime_seconds is not None else "-",
            }
        )

    containers.sort(key=lambda c: (c["service"] != "app", c["service"], c["name"]))
    running = [item for item in containers if item["state"] == "running"]
    app_replicas = [item for item in containers if item["service"] == "app"]
    running_replicas = [item for item in app_replicas if item["state"] == "running"]
    unhealthy = [item for item in app_replicas if item["health"] == "unhealthy"]
    return {
        "ok": True,
        "updated_at": now.isoformat(),
        "running_containers": len(running),
        "app_replicas": len(app_replicas),
        "running_replicas": len(running_replicas),
        "unhealthy_replicas": len(unhealthy),
        "desired_replicas": DESIRED_REPLICAS,
        "max_replicas": 10,
        **control_state(),
        "autoscaler_running": AUTOSCALER_PROCESS is not None and AUTOSCALER_PROCESS.poll() is None,
        "containers": containers,
    }


class LoadCoordinator:
    """Run one user-controlled continuous load and record its traffic distribution."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.state = self._empty_state()
        self.stop_event = threading.Event()
        self.worker_thread: threading.Thread | None = None

    @staticmethod
    def _empty_state() -> dict:
        return {
            "active": False,
            "stopping": False,
            "intensity": None,
            "workers": 0,
            "work_seconds": 0,
            "replica_floor": 3,
            "started_at": None,
            "finished_at": None,
            "elapsed_seconds": 0,
            "successful": 0,
            "failed": 0,
            "served_by": {},
            "last_error": None,
        }

    def snapshot(self) -> dict:
        with self.lock:
            view = json.loads(json.dumps(self.state))
        if view["started_at"]:
            started = datetime.fromisoformat(view["started_at"])
            ended = datetime.fromisoformat(view["finished_at"]) if view["finished_at"] else datetime.now(timezone.utc)
            view["elapsed_seconds"] = max(0, (ended - started).total_seconds())
        return view

    def start(self, intensity: str) -> tuple[bool, dict]:
        preset = LOAD_PRESETS.get(intensity)
        if not preset:
            return False, {"error": "Choose low, medium, or high intensity."}
        with self.lock:
            if self.state["active"]:
                return False, {"error": "A load run is already in progress."}
            try:
                set_replica_floor(preset["replica_floor"], intensity)
            except OSError as error:
                return False, {"error": f"Could not update the autoscaling request: {error}"}
            self.stop_event = threading.Event()
            self.state = {
                **self._empty_state(),
                "active": True,
                "intensity": intensity,
                "workers": preset["workers"],
                "work_seconds": preset["work_seconds"],
                "replica_floor": preset["replica_floor"],
                "started_at": datetime.now(timezone.utc).isoformat(),
            }

        thread = threading.Thread(target=self._run, args=(preset, self.stop_event), daemon=True)
        with self.lock:
            self.worker_thread = thread
        thread.start()
        return True, self.snapshot()

    def stop(self) -> tuple[bool, dict]:
        with self.lock:
            active = self.state["active"]
            if active:
                self.state["stopping"] = True
                stop_event = self.stop_event
        if not active:
            return False, {"error": "There is no active load run."}

        # Stop traffic even if updating the autoscaler's control file fails.
        stop_event.set()
        try:
            set_replica_floor(3, "load stopped")
        except OSError as error:
            with self.lock:
                self.state["last_error"] = f"Load stopped, but the replica floor could not reset: {error}"
            return False, {"error": f"Could not update the autoscaling request: {error}"}
        return True, self.snapshot()

    def wait_until_stopped(self, timeout: float = 6.0) -> bool:
        """Wait for active load workers to finish during process shutdown."""
        with self.lock:
            thread = self.worker_thread
        if thread is None or thread is threading.current_thread():
            return True
        thread.join(timeout=max(0.0, timeout))
        return not thread.is_alive()

    def _run(self, preset: dict, stop_event: threading.Event) -> None:
        try:
            with ThreadPoolExecutor(max_workers=preset["workers"]) as pool:
                futures = [
                    pool.submit(self._worker, preset["work_seconds"], stop_event)
                    for _ in range(preset["workers"])
                ]
                for future in futures:
                    try:
                        future.result()
                    except Exception as error:  # Keep the dashboard alive if a worker fails unexpectedly.
                        with self.lock:
                            self.state["failed"] += 1
                            self.state["last_error"] = str(error)[:240]
        finally:
            with self.lock:
                self.state["active"] = False
                self.state["stopping"] = False
                self.state["finished_at"] = datetime.now(timezone.utc).isoformat()
                started = datetime.fromisoformat(self.state["started_at"])
                self.state["elapsed_seconds"] = max(0, (datetime.now(timezone.utc) - started).total_seconds())

    def _worker(self, work_seconds: float, stop_event: threading.Event) -> None:
        target = f"{SERVICE_URL}/work?duration={work_seconds:.2f}"
        while not stop_event.is_set():
            try:
                request = urllib.request.Request(
                    target,
                    headers={"User-Agent": "LocalPlatform-Dashboard"},
                )
                with LOCAL_HTTP.open(request, timeout=5) as response:
                    result = json.loads(response.read().decode("utf-8"))
                    if response.status != 200:
                        raise RuntimeError(f"Service returned HTTP {response.status}")
                    if not isinstance(result, dict):
                        raise ValueError("Service returned an invalid JSON response")
                identity = result.get("container") or result.get("hostname") or "unknown"
                with self.lock:
                    self.state["successful"] += 1
                    counts = self.state["served_by"]
                    counts[identity] = counts.get(identity, 0) + 1
            except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError) as error:
                with self.lock:
                    self.state["failed"] += 1
                    self.state["last_error"] = str(error)[:240]
                stop_event.wait(0.15)


LOADS = LoadCoordinator()


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "LocalPlatformControl/1.0"

    def log_message(self, _format: str, *_args) -> None:
        return

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/":
            self._serve_file(APP_ROOT / "templates" / "control_panel.html", "text/html; charset=utf-8")
        elif path == "/static/dashboard.css":
            self._serve_file(APP_ROOT / "static" / "dashboard.css", "text/css; charset=utf-8")
        elif path == "/static/dashboard.js":
            self._serve_file(APP_ROOT / "static" / "dashboard.js", "text/javascript; charset=utf-8")
        elif path == "/api/status":
            try:
                self._json(200, platform_snapshot())
            except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as error:
                self._json(503, {"ok": False, "error": str(error)})
        elif path == "/api/load":
            self._json(200, LOADS.snapshot())
        elif path == "/api/metrics":
            try:
                self._json(200, metrics_snapshot())
            except (urllib.error.URLError, TimeoutError, OSError, RuntimeError, json.JSONDecodeError) as error:
                self._json(503, {"ok": False, "error": f"Prometheus metrics are not ready: {error}"})
        elif path == "/api/health":
            self._json(200, {"ok": True, "status": "control-panel-ready"})
        else:
            self._json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/load/stop":
            stopped, result = LOADS.stop()
            self._json(202 if stopped else 409, {"ok": stopped, **result})
            return
        if path != "/api/load":
            self._json(404, {"error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 4096:
                raise ValueError("Invalid request size")
            payload = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(payload, dict):
                raise ValueError("Request body must be a JSON object")
            intensity = payload.get("intensity", "")
        except (ValueError, json.JSONDecodeError):
            self._json(400, {"error": "Invalid request body."})
            return

        started, result = LOADS.start(intensity)
        self._json(202 if started else 409, {"ok": started, **result})

    def _serve_file(self, path: Path, content_type: str) -> None:
        try:
            self._send(200, path.read_bytes(), content_type)
        except OSError:
            self._json(500, {"error": "Dashboard assets are missing. Run from the project root."})


def validate_environment() -> None:
    print("Checking Docker Desktop and Compose...", flush=True)
    info = run_cli(["info"], timeout=30)
    if info.returncode != 0:
        details = info.stderr.strip() or info.stdout.strip() or "Docker did not respond."
        raise RuntimeError("Start Docker Desktop, then run this file again.\n" + details)

    config = run_cli(["compose", "config", "--quiet"])
    if config.returncode != 0:
        raise RuntimeError(config.stderr.strip() or "Docker Compose configuration is invalid.")

    

def start_platform(replicas: int) -> None:
    print(f"Starting the platform with {replicas} Flask replicas...", flush=True)
    started = subprocess.run(
        ["docker", "compose", "up", "--build", "--detach", "--scale", f"app={replicas}"],
        cwd=PROJECT_ROOT,
        check=False,
    )
    if started.returncode != 0:
        raise RuntimeError("Docker Compose could not start the platform. Review the messages above.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Start the Local Container Service Platform demo.")
    parser.add_argument("--replicas", type=int, default=3, help="Initial app replicas (3-10; default: 3).")
    parser.add_argument("--no-browser", action="store_true", help="Do not open the dashboard automatically.")
    parser.add_argument("--leave-stack", action="store_true", help="Keep Docker containers running after Ctrl+C.")
    args = parser.parse_args()
    if not 3 <= args.replicas <= 10:
        parser.error("--replicas must be between 3 and 10 to respect the autoscaler's minimum.")

    global DESIRED_REPLICAS, AUTOSCALER_PROCESS
    DESIRED_REPLICAS = args.replicas
    autoscaler = None
    server = None
    stack_started = False
    try:
        validate_environment()
        set_replica_floor(3, "startup")
        stack_started = True
        start_platform(args.replicas)

        print("Starting automatic CPU autoscaling...", flush=True)
        autoscaler = subprocess.Popen(
            [
                sys.executable,
                str(APP_ROOT / "autoscaler" / "autoscaler.py"),
                "--apply",
                "--control-file",
                str(CONTROL_FILE),
            ],
            cwd=PROJECT_ROOT,
        )
        AUTOSCALER_PROCESS = autoscaler

        server = ThreadingHTTPServer(("127.0.0.1", 8500), DashboardHandler)
        server.daemon_threads = True
        print("\nPlatform ready.", flush=True)
        print(f"Control dashboard: {DASHBOARD_URL}", flush=True)
        print("Dummy service through Traefik: http://localhost", flush=True)
        print("Prometheus: http://localhost:9090  |  Grafana: http://localhost:3000", flush=True)
        print("Press Ctrl+C here to stop the autoscaler and platform.\n", flush=True)
        if not args.no_browser:
            webbrowser.open(DASHBOARD_URL)
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\nStopping the demo...", flush=True)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"\nCould not start the demo: {error}", file=sys.stderr, flush=True)
        return 1
    finally:
        if server is not None:
            server.server_close()
        LOADS.stop()
        LOADS.wait_until_stopped(timeout=6)
        if autoscaler is not None and autoscaler.poll() is None:
            autoscaler.terminate()
            try:
                autoscaler.wait(timeout=5)
            except subprocess.TimeoutExpired:
                autoscaler.kill()
        if stack_started and not args.leave_stack:
            print("Stopping Compose services (Grafana data volume is preserved)...", flush=True)
            subprocess.run(["docker", "compose", "down"], cwd=PROJECT_ROOT, check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
