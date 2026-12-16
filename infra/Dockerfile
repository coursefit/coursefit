FROM ghcr.io/astral-sh/uv:0.11.32@sha256:df4cae8f3a96d175e2e5f992e597550000edbe78fdc2594d5cd8de1a217f504c AS uv
FROM public.ecr.aws/lambda/python:3.12@sha256:e881ffb725523200aa1c74dc5a111f43b0623038db483cc700a70829fb99db11 AS base
# Patch the pinned Lambda base without floating runtime package versions.
RUN dnf --releasever=latest install -y glibc-2.34-231.amzn2023.0.8 \
    gpgme-1.23.2-183.amzn2023 krb5-libs-1.21.3-8.amzn2023.0.3 \
    libyaml-0.2.5-5.amzn2023.0.3 rpm-4.16.1.3-29.amzn2023.0.10 \
    sqlite-libs-3.40.0-1.amzn2023.0.10 && dnf clean all
FROM base AS dependencies
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /build
COPY . .
ENV UV_PYTHON_DOWNLOADS=never
RUN uv sync --locked --no-dev --no-editable --package coursefit-admin --package coursefit-planning
# Build this stage separately to validate U1–U5 and U7 before the MCP app lands.
FROM base AS independent
COPY --from=dependencies /build/.venv/lib/python3.12/site-packages/ /var/task/
COPY infra/coursefit_bootstrap.py /var/task/
COPY rules/2026-27.yaml /var/task/rules/
USER 10001:10001
CMD ["coursefit_admin.lambda_handler.handler"]

FROM dependencies AS complete
RUN test -f apps/mcp-server/pyproject.toml && uv sync --locked --no-dev --no-editable --all-packages --no-install-package coursefit-bench
FROM base AS release
COPY --from=complete /build/.venv/lib/python3.12/site-packages/ /var/task/
COPY infra/coursefit_bootstrap.py /var/task/
COPY rules/2026-27.yaml /var/task/rules/
USER 10001:10001
CMD ["coursefit_server.lambda_handler.handler"]
