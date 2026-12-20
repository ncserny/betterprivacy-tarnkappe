# Build from the repository root with -f rust/Dockerfile.
FROM rust:1-bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends python3-venv \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY LICENSE NOTICE ./
COPY tarnkappe/model/ ./tarnkappe/model/
COPY rust/ ./rust/
RUN bash rust/package.sh && mkdir /out \
    && tar -xzf rust/target/tarnkappe-Linux-x86_64.tar.gz -C /out

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /out/tarnkappe /opt/tarnkappe
WORKDIR /opt/tarnkappe
USER 65532:65532
ENV BIND=0.0.0.0 PORT=8080
EXPOSE 8080
ENTRYPOINT ["/opt/tarnkappe/tarnkappe"]
CMD ["serve"]
