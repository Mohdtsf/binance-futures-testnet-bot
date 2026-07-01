FROM python:3.11-slim

LABEL maintainer="Tauseef" \
      description="Binance Futures Testnet Trading Bot"

# Prevent Python from writing .pyc files and buffering stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY . .

# Create logs directory
RUN mkdir -p logs

# Default entrypoint — interactive wizard
ENTRYPOINT ["python", "__main__.py"]
