FROM python:3.11-slim
WORKDIR /app
COPY telemetry/ telemetry/
COPY honeypots/ honeypots/
COPY traffic_generator/ traffic_generator/
COPY scripts/check.py check.py
USER 10001:10001
ENTRYPOINT ["python","-Bu","-m","telemetry"]
