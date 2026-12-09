FROM python:3.12-slim
WORKDIR /app
ARG EXTRAS=""
COPY pyproject.toml README.md ./
COPY src ./src
COPY data ./data
RUN if [ -n "$EXTRAS" ]; then pip install --no-cache-dir -e ".[$EXTRAS]"; else pip install --no-cache-dir -e .; fi
ENV DOCUMIND_DATA=/tmp/documind
# Hosts such as Render set $PORT; default to 8000 locally.
CMD ["sh", "-c", "uvicorn documind.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
