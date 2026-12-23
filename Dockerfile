FROM python:3.13.11-slim-bookworm@sha256:20080e807bfc404f8450b185cf0fc95d553462673598549613735f70a5b4d5d0

ARG AXIOM_BUILD_SHA=unknown
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    AXIOM_BUNDLE_ROOT=/captures AXIOM_RUNTIME_ROOT=/var/lib/axiom \
    AXIOM_BUILD_SHA=${AXIOM_BUILD_SHA}
WORKDIR /app
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 update && apt-get install -y --no-install-recommends poppler-utils curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 axiom \
    && useradd -M -u 10001 -g 10001 axiom \
    && install -d -o axiom -g axiom /var/lib/axiom
COPY requirements.lock ./
RUN python -m pip install --no-cache-dir --no-deps -r requirements.lock
COPY src /app/src
COPY scripts /app/scripts
COPY artifacts /app/artifacts
COPY docs /app/docs
USER 10001:10001
EXPOSE 8765
CMD ["python", "scripts/research_start.py"]
