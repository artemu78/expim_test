FROM --platform=$BUILDPLATFORM node:22-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src ./src
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EXPIM_DB=/data/expim.sqlite \
    EXPIM_DEMO=1
COPY backend/requirements-runtime.txt ./
RUN pip install --no-cache-dir -r requirements-runtime.txt \
    && useradd --uid 10001 --user-group --no-create-home expim \
    && mkdir /data && chown expim:expim /data
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/container.py ./
COPY --from=frontend /build/dist ./dist
USER expim
VOLUME /data
EXPOSE 8000
CMD ["python", "container.py"]
