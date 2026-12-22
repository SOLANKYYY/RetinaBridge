FROM python:3.12.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=5000
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY server.py inference.py fundus.py screening_policy.py preprocessing.py ./
COPY web/ ./web/
COPY models/manifest.json models/dr_model.onnx ./models/
USER 10001:10001
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s --start-period=45s --retries=3 CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/readyz',timeout=3).close()"
CMD ["sh", "-c", "exec python -m gunicorn server:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120 --no-control-socket"]
