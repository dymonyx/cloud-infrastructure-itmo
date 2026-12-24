FROM python:3.12-alpine
WORKDIR /app
RUN pip install --no-cache-dir 'mcp==1.26.0'
COPY server.py agent.py ./
USER 1000:1000
ENTRYPOINT ["python", "server.py"]
