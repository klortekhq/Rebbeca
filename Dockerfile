FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --system --uid 10001 --create-home --home-dir /var/lib/rebbeca rebbeca \
    && mkdir -p /opt/rebbeca /var/lib/rebbeca/data /var/lib/rebbeca/models /var/lib/rebbeca/projects /var/lib/rebbeca/backups /var/lib/rebbeca/cache \
    && chown -R rebbeca:rebbeca /opt/rebbeca /var/lib/rebbeca \
    && chmod 0700 /var/lib/rebbeca/data

WORKDIR /opt/rebbeca
COPY --chown=rebbeca:rebbeca rebbeca ./rebbeca
COPY --chown=rebbeca:rebbeca examples ./examples
COPY --chown=rebbeca:rebbeca assets ./assets
COPY --chown=rebbeca:rebbeca docs ./docs
COPY --chown=rebbeca:rebbeca README.md README.es.md LICENSE NOTICE CHANGELOG.md CONTRIBUTING.md SECURITY.md SBOM.json install.py pyproject.toml docker-compose.yml ./

USER rebbeca

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD ["python3", "-m", "rebbeca", "--data-dir", "/var/lib/rebbeca/data", "health"]

ENTRYPOINT ["python3", "-m", "rebbeca", "--data-dir", "/var/lib/rebbeca/data"]
CMD ["health"]
