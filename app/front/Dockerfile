# syntax=docker/dockerfile:1
# HANNA FRONT — imagem Next.js (passo 1 do plano §7).
# Build multi-stage com output standalone.

FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# URL pública da API vista pelo browser (build-time em apps estáticos).
# Host 8001 (compose mapeia 8001->8000 para evitar conflito local).
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8001/api/v1
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
# Usuário non-root.
RUN addgroup -g 10001 -S hanna && adduser -u 10001 -S hanna -G hanna
COPY --from=builder --chown=hanna:hanna /app/.next/standalone ./
COPY --from=builder --chown=hanna:hanna /app/.next/static ./.next/static
COPY --from=builder --chown=hanna:hanna /app/public ./public
USER hanna
EXPOSE 3000
ENV PORT=3000
ENV HOSTNAME=0.0.0.0
CMD ["node", "server.js"]
