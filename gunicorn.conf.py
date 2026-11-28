# One worker, several threads: sessions live in Postgres, the per-address limits in memory (one process).
bind = ["0.0.0.0:8080", "0.0.0.0:8081"]
workers = 1
threads = 8
worker_class = "gthread"
timeout = 30
graceful_timeout = 10
# no access log: it would hold addresses and the signed links in the URLs
accesslog = None
errorlog = "-"
loglevel = "info"
worker_tmp_dir = "/dev/shm"  # noqa: S108 - in memory, the file system is read-only
