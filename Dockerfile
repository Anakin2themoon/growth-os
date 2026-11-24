FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home preview && mkdir -p /app/.runtime && chown preview:preview /app/.runtime
COPY growth growth
COPY tools/validate_package.py tools/validate_package.py
COPY schemas schemas
COPY examples examples
USER preview
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT ["python","-m","growth.server"]
