# syntax=docker/dockerfile:1.6
# -----------------------------------------------------------------------------
# AI inference pipeline image for SentinelVision.
# Python 3.12 + CUDA 12.1 runtime for YOLOv8 / ultralytics inference.
# -----------------------------------------------------------------------------

FROM nvidia/cuda:12.1.1-cudnn8-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/models/huggingface \
    ULTRALYTICS_CONFIG_DIR=/models/ultralytics \
    TORCH_HOME=/models/torch

# ---------------------------------------------------------------------------
# System dependencies (OpenCV runtime libs + FFmpeg for RTSP ingestion).
# ---------------------------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3.12 \
        python3.12-distutils \
        python3.12-dev \
        python3-pip \
        ca-certificates \
        curl \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
        libgstreamer1.0-0 \
        gstreamer1.0-plugins-base \
        gstreamer1.0-plugins-good \
        gstreamer1.0-plugins-bad \
        gstreamer1.0-plugins-ugly \
        gstreamer1.0-libav \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/bin/python3.12 /usr/local/bin/python \
    && ln -sf /usr/bin/python3.12 /usr/local/bin/python3

# ---------------------------------------------------------------------------
# Python dependencies.
# torch is installed from the CUDA 12.1 wheel index for GPU support.
# ---------------------------------------------------------------------------
RUN python -m pip install --upgrade pip wheel setuptools

RUN python -m pip install --no-cache-dir \
        torch==2.3.0 \
        --index-url https://download.pytorch.org/whl/cu121

COPY requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt

# ---------------------------------------------------------------------------
# Application layout.
# ---------------------------------------------------------------------------
WORKDIR /app
COPY ai_pipeline /app/ai_pipeline

# Volume mount points for model weights and cached artifacts.
RUN mkdir -p /models /data /logs
VOLUME ["/models", "/data", "/logs"]

ENV PYTHONPATH=/app

# Sanity check: import the package on container start.
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD python -c "import ai_pipeline; print('ai_pipeline ok')" || exit 1

# Default entrypoint: a thin worker that the orchestrator can override.
CMD ["python", "-c", "import ai_pipeline; print('SentinelVision ai_pipeline ready')"]
