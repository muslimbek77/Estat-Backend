import os
import shutil

workers = int(os.getenv("GUNICORN_WORKERS", 1))
worker_class = "uvicorn.workers.UvicornWorker"
bind = "0.0.0.0:8000"
timeout = 60
errorlog = "-"
accesslog = "-"
keepalive = 5
max_requests = 1000
max_requests_jitter = 100

# Katta header orqali DoS ga qarshi cheklovlar
limit_request_line = 8190
limit_request_fields = 100
limit_request_field_size = 8190

# X-Forwarded-* faqat ishonchli proxy'dan qabul qilinadi (docker tarmog'idagi nginx IP lari)
forwarded_allow_ips = os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1")

# Prometheus: har bir worker metrikasini PROMETHEUS_MULTIPROC_DIR ga yozadi,
# master esa ularni yig'ib METRICS_PORT da beradi (port tashqariga ochilmaydi)
METRICS_DIR = os.getenv("PROMETHEUS_MULTIPROC_DIR")
METRICS_PORT = int(os.getenv("METRICS_PORT", 9100))


def on_starting(server):
    if METRICS_DIR:
        shutil.rmtree(METRICS_DIR, ignore_errors=True)
        os.makedirs(METRICS_DIR, exist_ok=True)


def when_ready(server):
    if not METRICS_DIR:
        return
    from prometheus_client import CollectorRegistry, multiprocess, start_http_server

    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    start_http_server(METRICS_PORT, registry=registry)


def child_exit(server, worker):
    if METRICS_DIR:
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(worker.pid)
