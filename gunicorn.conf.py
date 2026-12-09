"""Gunicorn settings (picked up automatically from the working directory).

The AI preview is CPU- and memory-heavy, so the defaults (one sync worker)
let a single upload freeze the whole site. This runs threads so other pages stay
responsive while one preview is processed (OpenCV releases the GIL), and the
app itself allows only one preview at a time per worker (see doors/views.py).

Tune with environment variables, no code change needed:
  WEB_CONCURRENCY   worker processes (default 1; each can hold a preview in RAM)
  GUNICORN_THREADS  threads per worker (default 4)
  GUNICORN_TIMEOUT  seconds before a stuck request is killed (default 60)
"""
import os

workers = int(os.environ.get('WEB_CONCURRENCY', '1'))
threads = int(os.environ.get('GUNICORN_THREADS', '4'))
worker_class = 'gthread'
timeout = int(os.environ.get('GUNICORN_TIMEOUT', '60'))
graceful_timeout = 30
keepalive = 5

# Recycle workers now and then so a slow memory leak can never grow unbounded.
max_requests = 1000
max_requests_jitter = 100

# Render sets PORT; gunicorn reads it, but be explicit.
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
accesslog = '-'
errorlog = '-'
