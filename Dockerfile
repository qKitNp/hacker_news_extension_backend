FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

# Set the working directory to /app
WORKDIR /app

# Enable bytecode compilation
ENV UV_COMPILE_BYTECODE=1

# Copy the lock file and pyproject.toml
COPY uv.lock pyproject.toml /app/

# Install the project's dependencies using the lock file and settings
RUN uv sync --frozen --no-install-project --no-dev

# Copy the rest of the project
COPY . /app/

# SQLite lives here — mount a volume in production for persistence
RUN mkdir -p /app/database

# Place the virtual environment in the path
ENV PATH="/app/.venv/bin:$PATH"

# Reset the entrypoint, don't invoke `uv`
ENTRYPOINT []

EXPOSE 8080

# Run the application
CMD ["fastapi", "run", "main.py", "--port", "8080", "--host", "0.0.0.0"]
