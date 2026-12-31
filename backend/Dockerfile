# Build context is the repository root so `mongo-init/` can be copied in:
#   docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    VALIDATION_SCHEMA_DIR=/app/mongo-init/validation

WORKDIR /app

COPY backend/requirements.txt backend/requirements-ml.txt ./

RUN pip install --no-cache-dir -r requirements.txt

# PyTorch is several GB - only bake it in when explicitly requested
# (compose passes INSTALL_ML from .env; flip it to true from phase 4/5).
ARG INSTALL_ML=false
RUN if [ "$INSTALL_ML" = "true" ]; then \
        pip install --no-cache-dir -r requirements-ml.txt; \
    fi

COPY backend/app ./app
COPY mongo-init ./mongo-init

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
