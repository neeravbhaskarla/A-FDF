# Devbox image — the sandboxed execution environment for agent tasks.
#
# Contains the full target-domain toolchain: JDK 21 + Maven for Java builds,
# Trivy for container/IaC scanning, Terraform for IaC, Azure CLI for ACR
# lookups, Python 3.11 for agent-skill helpers that run inside the box,
# plus an OWASP Dependency-Check NVD snapshot pre-seeded at
# ``/opt/dependency-check-data`` so offline runs don't have to download
# the CVE feed on first use.
#
# Network policy: the only outbound host allowed at runtime is
# ``nvd.nist.gov`` — for periodic NVD refreshes. Everything else is blocked
# by the host-side ``--network=none`` flag; `sandbox_manager.py` is the
# enforcement point. This Dockerfile documents the constraint so that
# whoever rebuilds the image doesn't accidentally bake in other services.
#
# Runs as UID 1000 (``devbox``) — never root — so mounted workspaces keep
# the repo owner's permissions.

FROM eclipse-temurin:21-jdk-jammy

ARG MAVEN_VERSION=3.9.9
ARG TERRAFORM_VERSION=1.9.8
ARG TRIVY_VERSION=0.56.2
ARG DEPCHECK_VERSION=10.0.4

ENV DEBIAN_FRONTEND=noninteractive \
    JAVA_HOME=/opt/java/openjdk \
    MAVEN_HOME=/opt/maven \
    PATH=/opt/maven/bin:/opt/java/openjdk/bin:/usr/local/bin:/usr/bin:/bin

RUN apt-get update && apt-get install -y --no-install-recommends \
        git \
        curl \
        ca-certificates \
        unzip \
        python3.11 \
        python3-pip \
        python3-venv \
        lsb-release \
        gnupg \
    && rm -rf /var/lib/apt/lists/*

# Maven
RUN curl -fsSL "https://archive.apache.org/dist/maven/maven-3/${MAVEN_VERSION}/binaries/apache-maven-${MAVEN_VERSION}-bin.tar.gz" \
        -o /tmp/maven.tar.gz \
    && tar -xzf /tmp/maven.tar.gz -C /opt \
    && mv /opt/apache-maven-${MAVEN_VERSION} /opt/maven \
    && rm /tmp/maven.tar.gz

# Terraform
RUN curl -fsSL "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_amd64.zip" \
        -o /tmp/terraform.zip \
    && unzip /tmp/terraform.zip -d /usr/local/bin \
    && rm /tmp/terraform.zip

# Trivy
RUN curl -fsSL "https://github.com/aquasecurity/trivy/releases/download/v${TRIVY_VERSION}/trivy_${TRIVY_VERSION}_Linux-64bit.tar.gz" \
        -o /tmp/trivy.tar.gz \
    && tar -xzf /tmp/trivy.tar.gz -C /usr/local/bin trivy \
    && rm /tmp/trivy.tar.gz

# Azure CLI — used by tools/mcp_servers/azure_mcp.py for ACR tag lookups.
RUN curl -sL https://aka.ms/InstallAzureCLIDeb | bash

# OWASP Dependency-Check CLI (the Maven plugin downloads the same data
# on first use — we bake the CLI too so agents can call it directly for
# the one-shot ``OwaspDepCheckAction`` path).
RUN curl -fsSL "https://github.com/jeremylong/DependencyCheck/releases/download/v${DEPCHECK_VERSION}/dependency-check-${DEPCHECK_VERSION}-release.zip" \
        -o /tmp/depcheck.zip \
    && unzip /tmp/depcheck.zip -d /opt \
    && ln -s /opt/dependency-check/bin/dependency-check.sh /usr/local/bin/dependency-check \
    && rm /tmp/depcheck.zip

# NVD data directory — bind-mounted at runtime or refreshed via a
# scheduled job. Empty at build time so the image stays small.
RUN mkdir -p /opt/dependency-check-data

# Python deps the devbox needs at runtime (lxml / javalang / pydantic).
COPY requirements.txt /tmp/requirements.txt
RUN pip3 install --no-cache-dir --break-system-packages -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

# Non-root user + workspace mount point.
RUN useradd --uid 1000 --create-home --shell /bin/bash devbox \
    && mkdir -p /opt/workspace \
    && chown -R devbox:devbox /opt/workspace /opt/dependency-check-data

USER devbox
WORKDIR /opt/workspace

# Devbox is driven entrypoint-less — sandbox_manager.py shells a specific
# command per action. A no-op ``sleep infinity`` keeps the container alive
# when used in long-lived mode.
CMD ["sleep", "infinity"]
