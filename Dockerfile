FROM python:3.13-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/foodexam.sqlite3 \
    LISTEN_PORT=8080

RUN adduser -D -H -u 10001 foodexam \
 && mkdir /data \
 && chown foodexam:foodexam /data

WORKDIR /app
COPY server.py /app/server.py
COPY public/ /app/public/

USER foodexam
EXPOSE 8080
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
ENTRYPOINT ["python", "/app/server.py"]
CMD ["serve"]
