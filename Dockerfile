# 1. build the page
FROM --platform=$BUILDPLATFORM node:22-alpine AS page
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN node build.mjs

# 2. keep only what runs
FROM node:22-alpine
LABEL org.opencontainers.image.title="Koi" org.opencontainers.image.description="See and talk to your Claude Code agents as little robots on floating islands" org.opencontainers.image.authors="Naing Shin Thant Zaw (Shin) and Claude"
WORKDIR /app
COPY server/ server/
COPY helper/ helper/
COPY --from=page /build/dist/ web/dist/
ARG IMAGE=shin31/koi
ENV KOI_IMAGE=$IMAGE
USER node
EXPOSE 4747
ENTRYPOINT ["node", "server/server.mjs"]
