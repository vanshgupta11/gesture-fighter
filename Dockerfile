FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 GF_ENVIRONMENT=production \
    GF_SERVER_BIND_HOST=0.0.0.0 GF_SERVER_PORT=8000
WORKDIR /app
COPY requirements-server.txt ./
RUN python -m pip install --no-cache-dir --require-hashes -r requirements-server.txt \
    && groupadd --gid 10001 fighter \
    && useradd --uid 10001 --gid fighter --no-create-home fighter
COPY server/ ./server/
COPY shared/ ./shared/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=2)"
CMD ["python", "-m", "server"]
