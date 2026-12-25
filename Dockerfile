# Local-only qualification adapter. No dependency downloads or host volumes.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY adapter.py qualification.py relay.py smoke.py executive_preview.py ./
COPY examples/qualification.json ./examples/qualification.json
USER 10001:10001
EXPOSE 8765
CMD ["python", "adapter.py", "--host", "0.0.0.0", "--allow-private-network"]
