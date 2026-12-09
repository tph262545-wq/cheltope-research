# linux/arm64 and linux/amd64: node:20-slim and python:3.11-slim are published for both.
# Build on the ARM server itself. Do not pass --platform linux/amd64.
# Stage 1: Build Frontend
FROM node:20-slim AS frontend-builder
WORKDIR /app/ui
COPY ui/package*.json ./
# Cap Node's heap so `npm ci` and Vite can finish on a 2 GB host.
ENV NODE_OPTIONS=--max-old-space-size=768
ENV NPM_CONFIG_AUDIT=false
ENV NPM_CONFIG_FUND=false
RUN npm ci --no-audit --no-fund
COPY ui/ ./
# Empty VITE_API_URL makes the built UI call the API on the same origin.
ARG VITE_API_URL=
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# Stage 2: Build Backend
# Copy from the frontend stage first so BuildKit does not run both installs at once.
FROM python:3.11-slim AS backend-builder
COPY --from=frontend-builder /app/ui/package.json /tmp/ui-package.json
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Stage 3: Final Image
FROM python:3.11-slim
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Copy backend
COPY --from=backend-builder /usr/local/lib/python3.11/site-packages/ /usr/local/lib/python3.11/site-packages/
COPY backend/ ./backend/
COPY application.py .
COPY LICENSE NOTICE ./

# Copy frontend build
COPY --from=frontend-builder /app/ui/dist/ ./ui/dist/

# Create reports directory
RUN mkdir -p reports pdfs

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PORT=8000
ENV SERVE_UI=1

# Expose the port
EXPOSE 8000

# Create a non-root user
RUN useradd -m -u 1000 appuser
RUN chown -R appuser:appuser /app
USER appuser

# Start command
CMD ["sh", "-c", "python -m uvicorn application:app --host 0.0.0.0 --port ${PORT:-8000}"] 