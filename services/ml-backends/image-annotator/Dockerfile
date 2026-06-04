FROM python:3.10-slim

# opencv headless 运行时依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 9101
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9101"]
