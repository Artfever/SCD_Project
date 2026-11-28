# M6 Knowledge Base
# Python 3.12.16
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
RUN useradd --system --uid 10001 --no-create-home app
WORKDIR /app
COPY --from=build /install /usr/local
# The cluster has no internet access for this service, so the models are part of the image
COPY src/__init__.py src/intelligence.py ./src/
ENV MODEL_DIR=/app/models ORT_DISABLE_TELEMETRY=1
RUN python -c "from src.intelligence import load_models; load_models()" \n && chmod -R a+rX /app/models
ENV MODELS_OFFLINE=1 HF_HUB_OFFLINE=1
COPY src/ ./src/
COPY fixtures/ ./fixtures/
USER 10001
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
