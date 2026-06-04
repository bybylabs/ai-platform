FROM python:3.10-slim

WORKDIR /app
COPY requirements.txt .
# CPU-only torch（GPU 由 docker-compose.gpu.yml 叠加）
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 9104
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9104"]
