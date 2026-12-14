FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CUE_HOME=/data OPENBLAS_NUM_THREADS=1
COPY requirements.lock .
RUN python -m pip install --only-binary=:all: --require-hashes --no-cache-dir -r requirements.lock && python -m pip check && mkdir /data && chown 10001:10001 /data
COPY agents.py jobs.py markup.py server.py guidance.py retrieval.py ranking.py worker.py ./
COPY web ./web
USER 10001:10001
EXPOSE 8877
HEALTHCHECK --interval=25s --timeout=4s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8877/health',timeout=3)"]
CMD ["python","server.py","--container"]
