# syntax=docker/dockerfile:1.7

FROM rust:1-slim-bookworm AS builder
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    pkg-config libssl-dev \
    && rm -rf /var/lib/apt/lists/*

COPY Cargo.toml Cargo.lock ./
COPY src ./src

RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/app/target \
    cargo build --release && cp target/release/pulse-server /app/pulse-server

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates libssl3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 -s /usr/sbin/nologin pulse \
    && mkdir -p /data && chown pulse:pulse /data

COPY --from=builder /app/pulse-server /usr/local/bin/pulse-server

USER pulse
WORKDIR /data
VOLUME ["/data"]
EXPOSE 3939

ENV PULSE_ADDR=0.0.0.0:3939 \
    PULSE_DB=/data/pulse.db

ENTRYPOINT ["pulse-server"]
