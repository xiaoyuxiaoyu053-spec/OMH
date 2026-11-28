FROM python:3.12-slim
WORKDIR /app
COPY server.py /app/server.py
RUN mkdir -p /data && chown -R 10001:10001 /app /data
ENV PLATFORM_HOST=0.0.0.0 PLATFORM_PORT=8080 PLATFORM_DATA=/data
VOLUME ["/data"]
EXPOSE 8080
USER 10001:10001
CMD ["python", "/app/server.py"]
