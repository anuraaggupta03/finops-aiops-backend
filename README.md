# FinOps + AIOps Backend Platform

Enterprise-grade backend for AWS FinOps, AIOps, SecOps and AI Cloud Optimization Platform.

## Features

- AWS EC2 Analytics
- CloudWatch Monitoring
- AWS Cost Explorer Integration
- Security Findings Detection
- AI Insights using Ollama
- AI ChatOps Assistant
- FastAPI REST APIs
- SQLite Database Integration

---

## Tech Stack

- Python
- FastAPI
- AWS SDK (Boto3)
- Ollama
- SQLite
- Uvicorn

---

## Setup

### Create Virtual Environment

```bash
python3 -m venv venv
```

### Activate Environment

```bash
source venv/bin/activate
```

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Run Backend

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2```

---

## API Documentation

```text
http://127.0.0.1:8000/docs
```

---

## Branch Strategy

- staging → development/testing
- production → stable release

---

## Author

Anurag Gupta
