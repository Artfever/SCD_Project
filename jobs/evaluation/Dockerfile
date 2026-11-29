# M13 evaluation job
# Python 3.12.16
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
RUN useradd --system --uid 10001 --no-create-home app && mkdir -p /app/results && chown 10001 /app/results
# The labelled set and the budgets are mounted, never baked into the image
ENV GATEWAY_URL=http://gateway:8000 LABELLED_DIR=/app/labelled RESULTS_DIR=/app/results CONFIG_DIR=/app/config
WORKDIR /app
COPY --from=build /install /usr/local
COPY src/ ./src/
USER 10001
CMD ["python", "-m", "src.harness"]
