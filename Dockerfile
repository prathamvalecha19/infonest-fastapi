FROM python:3.12-slim

WORKDIR /app

# Copy project files
COPY . .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Render will inject $PORT. We just expose something for docs.
EXPOSE 8000

# Use $PORT if provided, else 8000 for local docker run
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
