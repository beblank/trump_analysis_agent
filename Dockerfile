FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PORT=8080
ENV GOOGLE_GENAI_USE_VERTEXAI=1
ENV ALLOWED_EMAIL=test@gmail.com

# AlloyDB configuration (override at deploy time)
# ENV ALLOYDB_INSTANCE_URI=projects/tokyo-vigil-490600-m4/locations/us-central1/clusters/CLUSTER/instances/INSTANCE
# ENV ALLOYDB_DB_USER=macro_agent
# ENV ALLOYDB_DB_NAME=macro_intelligence
# ENV ALLOYDB_DB_PASSWORD=
# ENV ALLOYDB_IAM_AUTH=false

# MCP configuration (optional — uncomment when MCP servers are available)
# ENV MCP_CALENDAR_URL=
# ENV MCP_TASKMANAGER_URL=
# ENV MCP_NOTES_URL=

CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 0 main:app
