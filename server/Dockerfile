# Build from the repository root, after building the catalogue:
#   docker build -f server/Dockerfile -t gli-readiness-mcp .
# The image contains your built catalogue (GLI and CIS text): keep it in a private registry.
FROM python:3.13-slim
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
# poppler-utils and tesseract-ocr are only needed by ingest_mics (local mode); the HTTP server doesn't use them
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r server/requirements.txt
COPY catalogue/ catalogue/
# Optional: a MICS library made by tools/import_mics.py. Mount it at run time instead of baking it in:
#   docker run -v /path/to/mics:/app/mics:ro ...
COPY server/gli_mcp/ server/gli_mcp/
ENV GLI_CATALOGUE_DIR=/app/catalogue GLI_MICS_DIR=/app/mics PYTHONPATH=/app/server PORT=8000
# Required at run time (set as secrets on the host, never in this file):
#   GLI_MCP_API_KEYS      comma-separated customer API keys
#   GLI_MCP_SIGNING_KEYS  keyid:secret[,older-keyid:older-secret] for signing report.json
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz')"
CMD ["sh", "-c", "python -m gli_mcp.server --transport http --host 0.0.0.0 --port ${PORT}"]
