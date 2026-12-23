FROM python:3.12-slim-bookworm AS builder
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends gcc default-libmysqlclient-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*
COPY docker/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libmariadb3 poppler-utils fonts-dejavu-core gosu ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 gds && useradd --uid 10001 --gid gds --create-home gds
COPY --from=builder /install/ /usr/local/
COPY . .
RUN sed -i 's/\r$//' docker/entrypoint.sh && chmod 755 docker/entrypoint.sh && pip check
EXPOSE 8000
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["serve"]
