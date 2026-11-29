FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY dataonboard_tools ./dataonboard_tools
COPY *_server.py init_bucket.py ./
EXPOSE 8101 8102 8103
# the three MCP servers in one container, each on its own port (streamable HTTP, path /mcp)
CMD ["bash", "-c", "python inspection_server.py --http --port 8101 & python quality_server.py --http --port 8102 & python preparation_server.py --http --port 8103 & wait -n; exit 1"]
