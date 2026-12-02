FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core.py app.py train.py ./
COPY models ./models
COPY static ./static
COPY data/demo.csv ./data/demo.csv
COPY results/metrics.json ./results/metrics.json
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
