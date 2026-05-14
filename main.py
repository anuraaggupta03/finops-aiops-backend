from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import boto3
import requests

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from datetime import datetime, timedelta

from database import engine, SessionLocal
from models import Base, Resource

# =========================================================
# DATABASE
# =========================================================

Base.metadata.create_all(bind=engine)

# =========================================================
# FASTAPI
# =========================================================

app = FastAPI(
    title="FinOps + AIOps Platform",
    version="12.0"
)

# =========================================================
# CORS
# =========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# CONFIG
# =========================================================

AWS_REGION = "ap-south-1"

OLLAMA_MODEL = "phi3:mini"

# NGINX REVERSE PROXY URL
OLLAMA_URL = "http://13.127.179.188/api/generate"

# =========================================================
# FAST HTTP SESSION
# =========================================================

session = requests.Session()

retry_strategy = Retry(
    total=1,
    backoff_factor=0.3
)

adapter = HTTPAdapter(
    pool_connections=50,
    pool_maxsize=50,
    max_retries=retry_strategy
)

session.mount("http://", adapter)

# =========================================================
# REQUEST MODEL
# =========================================================

class ChatRequest(BaseModel):
    question: str

# =========================================================
# AWS CLIENTS
# =========================================================

ec2 = boto3.client(
    "ec2",
    region_name=AWS_REGION
)

cloudwatch = boto3.client(
    "cloudwatch",
    region_name=AWS_REGION
)

ce = boto3.client(
    "ce",
    region_name="us-east-1"
)

s3 = boto3.client(
    "s3",
    region_name=AWS_REGION
)

# =========================================================
# HOME
# =========================================================

@app.get("/")
def home():

    return {
        "message": "FinOps + AIOps Platform Running",
        "version": "12.0"
    }

# =========================================================
# HEALTH
# =========================================================

@app.get("/health")
def health():

    return {
        "status": "healthy"
    }

# =========================================================
# DASHBOARD SUMMARY
# =========================================================

@app.get("/api/dashboard-summary")
def dashboard_summary():

    try:

        response = ec2.describe_instances()

        total_instances = 0
        running_instances = 0
        stopped_instances = 0

        for reservation in response["Reservations"]:

            for instance in reservation["Instances"]:

                state = instance["State"]["Name"]

                if state == "terminated":
                    continue

                total_instances += 1

                if state == "running":
                    running_instances += 1

                elif state == "stopped":
                    stopped_instances += 1

        today = datetime.utcnow().date()

        start = str(today - timedelta(days=7))
        end = str(today)

        total_cost = 0

        try:

            cost_response = ce.get_cost_and_usage(

                TimePeriod={
                    'Start': start,
                    'End': end
                },

                Granularity='MONTHLY',

                Metrics=['UnblendedCost']
            )

            total_cost = round(float(
                cost_response['ResultsByTime'][0]['Total']['UnblendedCost']['Amount']
            ), 2)

        except:
            pass

        return {

            "total_instances": total_instances,

            "running_instances": running_instances,

            "stopped_instances": stopped_instances,

            "weekly_cost": total_cost
        }

    except Exception as e:

        return {
            "error": str(e)
        }

# =========================================================
# FAST CPU UTILIZATION
# =========================================================

def get_cpu_average(instance_id):

    try:

        cpu_metrics = cloudwatch.get_metric_statistics(

            Namespace='AWS/EC2',

            MetricName='CPUUtilization',

            Dimensions=[
                {
                    'Name': 'InstanceId',
                    'Value': instance_id
                }
            ],

            StartTime=datetime.utcnow() - timedelta(hours=1),

            EndTime=datetime.utcnow(),

            Period=300,

            Statistics=['Average']
        )

        datapoints = cpu_metrics.get("Datapoints", [])

        if datapoints:

            latest = sorted(
                datapoints,
                key=lambda x: x['Timestamp'],
                reverse=True
            )[0]

            return round(latest["Average"], 2)

    except:
        pass

    return 0

# =========================================================
# EC2 INVENTORY
# =========================================================

@app.get("/api/ec2")
def get_ec2_instances():

    db = SessionLocal()

    try:

        response = ec2.describe_instances()

        results = []

        for reservation in response["Reservations"]:

            for instance in reservation["Instances"]:

                state = instance["State"]["Name"]

                if state == "terminated":
                    continue

                instance_id = instance["InstanceId"]

                instance_type = instance["InstanceType"]

                cpu_avg = get_cpu_average(instance_id)

                recommendation = "Optimal"

                savings = "$0"

                utilization_status = "Healthy"

                if cpu_avg < 10:

                    utilization_status = "Underutilized"

                    recommendation = "Downsize Instance"

                    savings = "$15/month"

                elif cpu_avg > 75:

                    utilization_status = "High Usage"

                    recommendation = "Scale Up"

                efficiency_score = round(
                    min(cpu_avg / 10, 10),
                    2
                )

                estimated_cost = "$15"

                if "micro" in instance_type:
                    estimated_cost = "$8"

                elif "medium" in instance_type:
                    estimated_cost = "$25"

                elif "large" in instance_type:
                    estimated_cost = "$50"

                try:

                    existing = db.query(Resource).filter(
                        Resource.resource_id == instance_id
                    ).first()

                    if not existing:

                        db_resource = Resource(
                            resource_id=instance_id,
                            resource_type=instance_type,
                            state=state
                        )

                        db.add(db_resource)

                except:
                    pass

                results.append({

                    "instance_id": instance_id,

                    "instance_type": instance_type,

                    "state": state,

                    "cpu_avg": cpu_avg,

                    "utilization_status": utilization_status,

                    "efficiency_score": efficiency_score,

                    "estimated_cost": estimated_cost,

                    "monthly_savings": savings,

                    "recommendation": recommendation
                })

        db.commit()

        return {

            "total_instances": len(results),

            "instances": results
        }

    except Exception as e:

        return {
            "instances": [],
            "error": str(e)
        }

    finally:

        db.close()

# =========================================================
# COST ANALYSIS
# =========================================================

@app.get("/api/costs")
def get_aws_costs():

    try:

        today = datetime.utcnow().date()

        start = str(today - timedelta(days=7))
        end = str(today)

        response = ce.get_cost_and_usage(

            TimePeriod={
                'Start': start,
                'End': end
            },

            Granularity='DAILY',

            Metrics=['UnblendedCost'],

            GroupBy=[
                {
                    'Type': 'DIMENSION',
                    'Key': 'SERVICE'
                }
            ]
        )

        services = []

        for day in response['ResultsByTime']:

            for group in day['Groups']:

                service = group['Keys'][0]

                amount = float(
                    group['Metrics']['UnblendedCost']['Amount']
                )

                if amount > 0:

                    services.append({

                        "service": service,

                        "cost": round(amount, 2)
                    })

        services.sort(
            key=lambda x: x["cost"],
            reverse=True
        )

        return {
            "top_services": services[:10]
        }

    except Exception as e:

        return {
            "top_services": [],
            "error": str(e)
        }

# =========================================================
# SECURITY
# =========================================================

@app.get("/api/security")
def security_findings():

    findings = []

    try:

        security_groups = ec2.describe_security_groups()

        for sg in security_groups["SecurityGroups"]:

            for permission in sg.get("IpPermissions", []):

                for ip_range in permission.get("IpRanges", []):

                    if ip_range.get("CidrIp") == "0.0.0.0/0":

                        findings.append({

                            "resource": sg["GroupName"],

                            "issue": "Public ingress open to internet",

                            "severity": "High"
                        })

    except:
        pass

    return {

        "total_findings": len(findings),

        "findings": findings
    }

# =========================================================
# FAST OLLAMA CALL
# =========================================================

def generate_ai_response(prompt):

    payload = {

        "model": OLLAMA_MODEL,

        "prompt": prompt,

        "stream": False,

        "options": {

            "temperature": 0,

            "num_predict": 20,

            "num_ctx": 128,

            "top_k": 20,

            "top_p": 0.7
        }
    }

    response = session.post(

        OLLAMA_URL,

        json=payload,

        timeout=45
    )

    result = response.json()

    return result.get(
        "response",
        "No AI response generated."
    )

# =========================================================
# AI INSIGHTS
# =========================================================

@app.get("/api/ai-insights")
def get_ai_insights():

    try:

        prompt = """
Give short AWS optimization tips.
Focus:
1. Cost
2. Security
3. Performance

Maximum 5 lines.
"""

        answer = generate_ai_response(prompt)

        return {
            "ai_insights": answer
        }

    except Exception as e:

        return {
            "ai_insights": f"Ollama Error: {str(e)}"
        }

# =========================================================
# AI CHAT
# =========================================================

@app.post("/api/chat")
def ai_chat(request: ChatRequest):

    try:

        prompt = f"""
AWS Question:
{request.question}

Answer in maximum 4 short lines only.
"""

        answer = generate_ai_response(prompt)

        return {

            "question": request.question,

            "answer": answer
        }

    except Exception as e:

        return {

            "answer": f"AI Chat Error: {str(e)}"
        }