FROM python:3.12-slim-bookworm
RUN pip install --no-cache-dir 'litellm[proxy]==1.114.2'
ENV HOME=/tmp LITELLM_LOCAL_MODEL_COST_MAP=True LITELLM_TELEMETRY=False
USER 65532:65532
COPY config.yaml /config.yaml
ENTRYPOINT ["litellm", "--config", "/config.yaml", "--host", "0.0.0.0", "--port", "4000"]
