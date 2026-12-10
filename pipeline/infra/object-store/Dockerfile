# Build the archived upstream releases by immutable Git commit.
FROM golang:1.23-bookworm AS builder
ARG COMPONENT
ARG REVISION
WORKDIR /src
RUN mkdir -p /out && git init && git remote add origin "https://github.com/minio/${COMPONENT}.git" && \
    git fetch --depth 1 origin "${REVISION}" && git checkout --detach FETCH_HEAD && \
    test "$(git rev-parse HEAD)" = "${REVISION}" && \
    CGO_ENABLED=0 go build -p 2 -trimpath -o "/out/${COMPONENT}" .

FROM debian:bookworm-slim
COPY --from=builder /out/ /usr/local/bin/
ENTRYPOINT ["minio"]
