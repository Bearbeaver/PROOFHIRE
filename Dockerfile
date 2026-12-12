FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PROOFHIRE_INSTANCE=/data

WORKDIR /app
ARG INSTALL_TRAINING=0
COPY requirements-runtime.txt requirements-training.txt ./
RUN pip install --no-cache-dir -r requirements-runtime.txt \
    && if [ "$INSTALL_TRAINING" = "1" ]; then pip install --no-cache-dir -r requirements-training.txt; fi \
    && useradd --create-home --uid 10001 proofhire \
    && mkdir -p /data \
    && chown -R proofhire:proofhire /app /data

COPY --chown=proofhire:proofhire backend ./backend
COPY --chown=proofhire:proofhire engine ./engine
COPY --chown=proofhire:proofhire run_all.py ./run_all.py
COPY --chown=proofhire:proofhire start_render.py ./start_render.py

USER proofhire
EXPOSE 5000 5001

