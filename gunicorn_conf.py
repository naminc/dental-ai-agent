"""Gunicorn settings for the aaPanel deployment on the Linux server."""

chdir = "/www/wwwroot/dental-ai"

workers = 1
threads = 1

user = "www"
worker_class = "uvicorn.workers.UvicornWorker"

bind = "127.0.0.1:8001"

pidfile = "/www/wwwroot/dental-ai/gunicorn.pid"
accesslog = "/www/wwwlogs/python/dental-ai/gunicorn_access.log"
errorlog = "/www/wwwlogs/python/dental-ai/gunicorn_error.log"

loglevel = "info"
timeout = 300
graceful_timeout = 30
keepalive = 75

max_requests = 500
max_requests_jitter = 50
