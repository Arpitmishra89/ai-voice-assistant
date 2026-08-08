FROM python:3.11-slim
# Force stdin, stdout and stderr to be totally unbuffered for CloudWatch logs
ENV PYTHONUNBUFFERED=1
# Prevent Python from writing pyc files to disc
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apt-get update && apt-get install -y \
    ffmpeg \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --upgrade pip
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "agent.py", "start"]