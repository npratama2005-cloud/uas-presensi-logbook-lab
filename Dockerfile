FROM docker:29-cli AS docker

FROM jenkins/jenkins:lts
USER root

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 curl \
    && rm -rf /var/lib/apt/lists/*

# Docker CLI + plugin compose dan buildx, daemon-nya tetap milik laptop
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins
