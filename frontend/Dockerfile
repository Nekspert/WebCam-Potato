FROM node:22-bookworm-slim AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
COPY frontend/packages/mock-backend/package.json ./packages/mock-backend/
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src ./src
COPY frontend/packages/mock-backend/src ./packages/mock-backend/src
ARG BUILD_MODE=prod
ARG VITE_API_BASE=""
ARG VITE_WS_BASE=""
ARG VITE_TURN_FALLBACK_ENABLED=false
ARG VITE_USE_MOCKS=false
RUN npm run build -- --mode "$BUILD_MODE"

FROM nginx:stable-alpine
COPY infrastructure/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80 443
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD wget -q -O /dev/null http://127.0.0.1/
