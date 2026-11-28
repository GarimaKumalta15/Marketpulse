FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV MARKETPULSE_ENV=production PYTHONUNBUFFERED=1
EXPOSE 8000
# builds the demo database on first start; SECRET_KEY must be provided:  docker run -e SECRET_KEY=... -p 8000:8000 marketpulse
CMD ["sh", "-c", "[ -f marketplace.db ] || python generate_data.py; gunicorn -w 2 -b 0.0.0.0:${PORT:-8000} app:app"]
