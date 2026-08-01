# Built from the repository root so the seed database in ../seeds is inside the build context.
#   docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/manage.py ./
COPY backend/config ./config
COPY backend/analytics ./analytics

# The seed ships inside the image, so the API has data with no setup step. Nothing in the app
# ever writes to it: connections are opened with mode=ro.
COPY seeds /seeds
ENV DATASET_PATH=/seeds/analytics/dataset.sqlite

EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", "--access-logfile", "-"]
