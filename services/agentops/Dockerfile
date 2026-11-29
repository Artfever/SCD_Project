# M13 AgenticOps
# Python 3.12.16
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
# The trace folder exists in the image so a new volume gets the right owner
RUN useradd --system --uid 10001 --no-create-home app && mkdir -p /app/traces && chown 10001 /app/traces
WORKDIR /app
COPY --from=build /install /usr/local
COPY src/ ./src/
USER 10001
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
