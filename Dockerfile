# Dockerfile for Data Analyst Agent
# Built by `agents deploy` or manually

FROM ghcr.io/astral-sh/uv:0.11-debian-slim

# Install CA certificates for TLS verification
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Environment variables for uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Copy project files
COPY . .

# Install dependencies
RUN uv sync --frozen --no-dev \
 && useradd --create-home --shell /usr/sbin/nologin agent \
 && chown -R agent:agent /app

# Run as non-root
USER agent

# Start the worker
CMD ["agents", "run-worker"]
