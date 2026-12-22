FROM python:3.13-slim
# mifit 0.4.1, fijado al commit revisado: maneja la cuenta de Xiaomi, no se actualiza solo.
RUN pip install --no-cache-dir https://github.com/Jenwein/mifit/archive/65c984f55eaba804824bc3720cdc80e85db7e891.tar.gz \
 && useradd --uid 10001 --home-dir /data --no-create-home panel \
 && install -d -m 700 -o panel -g panel /data
ENV HOME=/data ABUELO_DIR=/data/panel MIFIT_BIN=/usr/local/bin/mifit PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY sync.py server.py panel.html bricolage.woff2 ./
# Si un test falla, no hay imagen y no se despliega.
COPY test_sync.py /tmp/tests/
RUN PYTHONPATH=/app python -W ignore /tmp/tests/test_sync.py
USER panel
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --start-interval=2s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/salud', timeout=4)"]
CMD ["python", "server.py"]
