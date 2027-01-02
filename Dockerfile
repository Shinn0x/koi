# 1. build the page
FROM --platform=$BUILDPLATFORM node:22-alpine AS page
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
COPY LICENSE /LICENSE
RUN node build.mjs

# 2. keep only what runs
FROM python:3.14-alpine
LABEL org.opencontainers.image.title="Koi" org.opencontainers.image.description="See and talk to your Claude Code agents as little robots on floating islands" org.opencontainers.image.authors="Naing Shin Thant Zaw (Shin) and Claude"
WORKDIR /app
COPY helper/ helper/
COPY --from=page /build/dist/ web/dist/
ARG IMAGE=shin31/koi
# Inside the container the page has to listen on every address. Docker opens it to this computer only.
ENV KOI_IMAGE=$IMAGE KOI_HOST=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
USER nobody
EXPOSE 4747
ENTRYPOINT ["python3", "helper/page.py"]
