ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE}

ARG PIP_INDEX_URL=https://pypi.org/simple
# PDD and 51job need a headless Chromium; set INSTALL_PLAYWRIGHT=0 to skip it.
ARG INSTALL_PLAYWRIGHT=1
ARG PLAYWRIGHT_DOWNLOAD_HOST=
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_INDEX_URL=${PIP_INDEX_URL} \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir --retries 5 --timeout 120 -r /app/requirements.txt
RUN if [ "$INSTALL_PLAYWRIGHT" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends libatomic1 && \
      python -m pip install --no-cache-dir --retries 5 --timeout 120 playwright==1.66.0 && \
      if [ -n "$PLAYWRIGHT_DOWNLOAD_HOST" ]; then export PLAYWRIGHT_DOWNLOAD_HOST; else unset PLAYWRIGHT_DOWNLOAD_HOST; fi && \
      python -m playwright install --with-deps chromium && \
      rm -rf /var/lib/apt/lists/*; \
    fi

COPY . /app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
