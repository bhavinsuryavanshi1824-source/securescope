# SecureScope AI backend image for Render's Docker runtime.
# One process only: scan jobs run inside this Uvicorn worker.

FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Nmap is an OS package. Debian's "nmap" package depends on "nmap-common",
# which ships the nmap-services data file that --top-ports needs.
RUN apt-get update \
    && apt-get install -y --no-install-recommends nmap \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# .dockerignore keeps tests, caches and the unused SQLite modules out.
COPY backend ./backend

# The scanner runs "nmap -sT" (connect scan), which needs no raw-socket
# privileges, and the API writes nothing to disk, so a non-root user is enough.
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin securescope
USER securescope

# Render sets PORT (10000 by default). One worker, bound to every interface.
EXPOSE 10000
CMD ["sh", "-c", "python -m uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
