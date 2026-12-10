FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
COPY requirements.txt .
RUN pip install --only-binary=:all: --no-cache-dir -r requirements.txt
COPY core core
COPY tests tests
COPY dataset.py service.py train.py ui.py ./
CMD ["python", "-m", "uvicorn", "service:app", "--host", "0.0.0.0"]
