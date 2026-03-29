"""Cloud Auto-Scaler Orchestrator"""

import time, math, logging, subprocess
from datetime import datetime
import urllib.request, json

PROMETHEUS_URL = "http://localhost:9090"
GCP_PROJECT = "vcc-assignment-488811"
GCP_ZONE = "us-central1-a"
GCP_MIG_NAME = "flask-app-mig"
SCALE_OUT_THRESHOLD = 75.0
SCALE_IN_THRESHOLD = 30.0
BREACH_DURATION = 60
COOLDOWN = 300
POLL_INTERVAL = 15
MAX_INSTANCES = 5
MIN_INSTANCES = 1

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("/var/log/autoscaler/events.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


def query(promql):
    try:
        url = f"{PROMETHEUS_URL}/api/v1/query?query={urllib.request.quote(promql)}"
        with urllib.request.urlopen(url, timeout=10) as r:
            data = json.loads(r.read())
        results = data.get("data", {}).get("result", [])
        return float(results[0]["value"][1]) if results else 0.0
    except Exception as e:
        log.error(f"Prometheus query failed: {e}")
        return 0.0


def get_cpu():
    return query('100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[2m])) * 100)')


def gcloud(*args):
    result = subprocess.run(
        ["gcloud"] + list(args), capture_output=True, text=True, timeout=60
    )
    return result.stdout.strip(), result.returncode


def get_instance_count():
    out, code = gcloud(
        "compute",
        "instance-groups",
        "managed",
        "describe",
        GCP_MIG_NAME,
        "--zone",
        GCP_ZONE,
        "--project",
        GCP_PROJECT,
        "--format=value(targetSize)",
    )
    return int(out or "0") if code == 0 else 0


def resize(target):
    target = max(MIN_INSTANCES, min(MAX_INSTANCES, target))
    _, code = gcloud(
        "compute",
        "instance-groups",
        "managed",
        "resize",
        GCP_MIG_NAME,
        "--size",
        str(target),
        "--zone",
        GCP_ZONE,
        "--project",
        GCP_PROJECT,
        "--quiet",
    )
    return code == 0


class Scaler:
    def __init__(self):
        self.breach_start = None
        self.last_scale = None
        self.gcp_count = get_instance_count()

    def in_cooldown(self):
        if not self.last_scale:
            return False
        return (datetime.now() - self.last_scale).total_seconds() < COOLDOWN

    def run(self):
        log.info("=" * 55)
        log.info("Auto-Scaler started")
        log.info("=" * 55)
        while True:
            try:
                self._tick()
            except Exception as e:
                log.error(f"Tick error: {e}")
            time.sleep(POLL_INTERVAL)

    def _tick(self):
        cpu = get_cpu()
        log.info(f"CPU: {cpu:.1f}% | GCP instances: {self.gcp_count}")

        breaching = cpu > SCALE_OUT_THRESHOLD
        recovering = cpu < SCALE_IN_THRESHOLD

        if breaching:
            if not self.breach_start:
                self.breach_start = datetime.now()
            elapsed = (datetime.now() - self.breach_start).total_seconds()
            if elapsed >= BREACH_DURATION and not self.in_cooldown():
                need = self.gcp_count + 1
                if need <= MAX_INSTANCES:
                    log.warning(f"SCALING OUT --> {need} GCP instances")
                    if resize(need):
                        self.gcp_count = need
                        self.last_scale = datetime.now()
                        self.breach_start = None
        elif recovering and self.gcp_count > MIN_INSTANCES:
            if not self.in_cooldown():
                new = self.gcp_count - 1
                log.info(f"SCALING IN --> {new} GCP instances")
                if resize(new):
                    self.gcp_count = new
                    self.last_scale = datetime.now()
            self.breach_start = None
        else:
            self.breach_start = None


if __name__ == "__main__":
    Scaler().run()
EOF
