# PostgreSQL 16 + TimescaleDB + pgvector. Same Alpine base and data directory as postgres:16-alpine,
# so an existing volume keeps working.
FROM timescale/timescaledb:latest-pg16
ARG PGVECTOR_VERSION=v0.8.0
RUN apk add --no-cache --virtual .build git build-base \
 && git clone --depth 1 --branch ${PGVECTOR_VERSION} https://github.com/pgvector/pgvector.git /tmp/pgvector \
 && cd /tmp/pgvector && make with_llvm=no OPTFLAGS="" && make with_llvm=no install \
 && rm -rf /tmp/pgvector && apk del .build
