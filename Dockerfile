FROM python:3.12.10-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CUE_HOME=/data OPENBLAS_NUM_THREADS=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check && mkdir /data && chown 10001:10001 /data
COPY agents.py jobs.py markup.py server.py guidance.py retrieval.py worker.py ./
COPY web ./web
USER 10001:10001
EXPOSE 8877
HEALTHCHECK --interval=25s --timeout=4s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8877/health',timeout=3)"]
CMD ["python","server.py","--container"]
