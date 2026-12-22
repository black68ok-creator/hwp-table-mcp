FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    APIFY_LOCAL_STORAGE_DIR=/storage

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY pyproject.toml README.md ./
COPY hwp_table_mcp ./hwp_table_mcp
COPY fixtures ./fixtures

RUN useradd --create-home appuser && mkdir -p /storage && chown -R appuser /storage /app
USER appuser

EXPOSE 8000
# Default: REST API. MCP over stdio: python -m hwp_table_mcp.mcp_server
# On Apify (APIFY_IS_AT_HOME is set) the Actor entrypoint runs instead.
CMD ["sh", "-c", "if [ -n \"$APIFY_IS_AT_HOME\" ]; then python -m hwp_table_mcp.actor_main; else python -m uvicorn hwp_table_mcp.api:app --host 0.0.0.0 --port $PORT; fi"]
