FROM node:24-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.14-slim
# "nobody" has no home folder, and gunicorn wants one for its control socket.
ENV PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app/backend
COPY requirements.txt /app/
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist
USER nobody
# One worker, so every request shares the in-process cache. Threads wait on the APIs.
CMD ["sh", "-c", "gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 8 --timeout 180 --worker-tmp-dir /dev/shm"]
