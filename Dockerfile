FROM python:3.12-slim

# Install system dependencies needed for building packages and running Playwright
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements.txt to container
COPY requirements.txt .

# Install python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download SentenceTransformer model weights during build to cache them
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Install Playwright and its system dependencies for chromium
RUN playwright install --with-deps chromium

# Copy application files
COPY . .

# Expose the API server port
EXPOSE 8001

# Command to start uvicorn without reloading to prevent reload loops
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8001"]
