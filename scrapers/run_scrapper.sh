#!/bin/bash
# Runs the scraper on the EC2 host. Airflow calls this through AWS SSM.
# Paths default to the original EC2 layout; override them in the environment if yours differ.
VENV_DIR="${VENV_DIR:-/home/ubuntu/kazi-env}"
PROJECT_DIR="${PROJECT_DIR:-/home/ubuntu/kazi-project}"
LOG_FILE="${LOG_FILE:-/home/ubuntu/scraper.log}"

echo "[INFO] Activating environment at $(date)" >> "$LOG_FILE"
source "$VENV_DIR/bin/activate"
cd "$PROJECT_DIR"   # so load_dotenv() picks up $PROJECT_DIR/.env (S3_BUCKET, S3_PREFIX)
xvfb-run -a python3 "$PROJECT_DIR/kazi-job-data.py" >> "$LOG_FILE" 2>&1
