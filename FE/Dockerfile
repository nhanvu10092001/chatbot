# Node >= 22.22 is required by react-router@8 (and vitest/jsdom used in CI).
# Node 24 is the current Active LTS line.
# Stage 1: Build React frontend and Express server bundle
FROM node:24-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

# Stage 2: Production runtime image
FROM node:24-alpine AS runner

WORKDIR /app

ENV NODE_ENV=production
ENV PORT=3000
ENV BACKEND_URL=http://backend:8000

COPY package*.json ./
RUN npm ci --omit=dev

COPY --from=builder /app/dist ./dist

EXPOSE 3000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD wget --no-verbose --tries=1 --spider http://frontend:3000/ || exit 1

CMD ["node", "dist/server.cjs"]
