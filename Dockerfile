FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home recipe
COPY gateway gateway
COPY services services
COPY migrations migrations
COPY --chown=recipe:recipe scripts scripts
USER recipe
ENV PORT=8080
EXPOSE 8080
CMD ["bash", "scripts/start.sh"]
