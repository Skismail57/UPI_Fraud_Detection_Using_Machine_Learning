FROM node:20-alpine AS builder

WORKDIR /app

# Install dependencies first for better layer caching.
COPY web/package.json web/package-lock.json ./
RUN npm ci

# Application code.
COPY web ./

# Build-time API base URL (overridable). Points at the backend service.
ARG NEXT_PUBLIC_API_BASE=http://localhost:8000
ENV NEXT_PUBLIC_API_BASE=$NEXT_PUBLIC_API_BASE

RUN npm run build

EXPOSE 3000

ENV NODE_ENV=production
CMD ["npm", "run", "start", "--", "-H", "0.0.0.0", "-p", "3000"]
