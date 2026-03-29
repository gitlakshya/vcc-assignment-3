"""
Flask Sample Application — Cloud Auto-Scale Demo
=================================================
Endpoints:
  GET /         → Homepage with system info
  GET /health   → Health check (JSON)
  GET /stress   → CPU stress endpoint (for triggering auto-scale)
  GET /metrics  → Prometheus metrics endpoint
"""

import os
import time
import math
import socket
import psutil
from flask import Flask, jsonify
from prometheus_client import Counter, Gauge, generate_latest, CONTENT_TYPE_LATEST
from flask import Response

app = Flask(__name__)

# ─── Prometheus Metrics ───────────────────────────────────────
REQUEST_COUNT = Counter("app_requests_total", "Total HTTP requests", ["endpoint"])
CPU_GAUGE = Gauge("app_cpu_percent", "Current CPU utilization %")
MEMORY_GAUGE = Gauge("app_memory_percent", "Current Memory utilization %")
RESPONSE_TIME = Gauge("app_response_seconds", "Response time in seconds", ["endpoint"])


def update_system_metrics():
    """Update Prometheus gauges with current system metrics."""
    CPU_GAUGE.set(psutil.cpu_percent(interval=0.1))
    MEMORY_GAUGE.set(psutil.virtual_memory().percent)


# ─── Routes ───────────────────────────────────────────────────
@app.route("/")
def index():
    REQUEST_COUNT.labels(endpoint="/").inc()
    update_system_metrics()
    hostname = socket.gethostname()
    cpu = psutil.cpu_percent()
    mem = psutil.virtual_memory()
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Cloud Auto-Scale Demo</title>
        <meta http-equiv="refresh" content="5">
        <style>
            body {{ font-family: Arial, sans-serif; max-width: 800px; margin: 50px auto; padding: 20px; }}
            .metric {{ background: #f0f4ff; border-left: 4px solid #2E75B6; padding: 15px; margin: 10px 0; border-radius: 4px; }}
            .warn {{ border-left-color: #E67E22; background: #fff8f0; }}
            .crit {{ border-left-color: #C0392B; background: #fff0f0; }}
            h1 {{ color: #1A3C5E; }}
        </style>
    </head>
    <body>
        <h1>Cloud Auto-Scale Demo Application</h1>
        <div class="metric">
            <strong>Hostname:</strong> {hostname}
        </div>
        <div class="metric {"crit" if cpu > 75 else "warn" if cpu > 50 else ""}">
            <strong>CPU Usage:</strong> {cpu:.1f}%
            {"⚠ AUTO-SCALING TRIGGERED" if cpu > 75 else ""}
        </div>
        <div class="metric {"crit" if mem.percent > 75 else "warn" if mem.percent > 50 else ""}">
            <strong>Memory Usage:</strong> {mem.percent:.1f}%
            ({mem.used // 1024 // 1024} MB / {mem.total // 1024 // 1024} MB)
        </div>
        <hr>
        <p><a href="/stress">Trigger Stress Test</a> | 
           <a href="/health"> Health Check</a> | 
           <a href="/metrics"> Metrics</a></p>
    </body>
    </html>
    """


@app.route("/health")
def health():
    REQUEST_COUNT.labels(endpoint="/health").inc()
    return jsonify(
        {
            "status": "healthy",
            "hostname": socket.gethostname(),
            "cpu_percent": psutil.cpu_percent(),
            "memory_percent": psutil.virtual_memory().percent,
            "timestamp": time.time(),
        }
    )


@app.route("/stress")
def stress():
    """CPU stress endpoint — runs a heavy computation for 5 seconds."""
    REQUEST_COUNT.labels(endpoint="/stress").inc()
    start = time.time()

    # Burn CPU for 5 seconds
    deadline = start + 5.0
    result = 0.0
    while time.time() < deadline:
        for i in range(10000):
            result += math.sqrt(i) * math.log(i + 1)

    elapsed = time.time() - start
    RESPONSE_TIME.labels(endpoint="/stress").set(elapsed)
    update_system_metrics()

    return jsonify(
        {
            "message": "Stress test complete",
            "duration_seconds": round(elapsed, 3),
            "cpu_after": psutil.cpu_percent(),
            "result": result,  # prevent optimization
        }
    )


@app.route("/metrics")
def metrics():
    """Prometheus metrics scrape endpoint."""
    update_system_metrics()
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, threaded=True)
