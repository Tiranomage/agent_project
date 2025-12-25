FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://ollama.com/install.sh | sh

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY .env.example .env
COPY *.py .
COPY utils.py .
COPY tools.py .
COPY agent.py .
COPY bot.py .
COPY database.py .
COPY main.py .

EXPOSE 8000

CMD ["python", "main.py"]