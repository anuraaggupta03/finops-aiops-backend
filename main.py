from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import boto3
import requests

from datetime import datetime, timedelta

from database import engine, SessionLocal
from models import Base, Resource

# =========================================================
# CREATE TABLES
# =========================================================

Base.metadata.create_all(bind=engine)

# =========================================================
# FASTAPI APP
# =========================================================

app = FastAPI(
    title="FinOps + AIOps Platform",
    version="10.0"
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

OLLAMA_URL = "http://13.127.179.188:11434/api/generate"

# =========================================================
# CHAT REQUEST MODEL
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
        "version": "10.0"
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

            if state == "stopped":
                stopped_instances += 1

    today = datetime.utcnow().date()

    start = str(today - timedelta(days=7))
    end = str(today)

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

    return {

        "total_instances": total_instances,

        "running_instances": running_instances,

        "stopped_instances": stopped_instances,

        "weekly_cost": total_cost
    }

# =========================================================
# EC2 INVENTORY + METRICS
# =========================================================

@app.get("/api/ec2")
def get_ec2_instances():

    db = SessionLocal()

    response = ec2.describe_instances()

    results = []

    for reservation in response["Reservations"]:

        for instance in reservation["Instances"]:

            state = instance["State"]["Name"]

            if state == "terminated":
                continue

            instance_id = instance["InstanceId"]

            instance_type = instance["InstanceType"]

            # =====================================================
            # CPU UTILIZATION
            # =====================================================

            cpu_avg = 0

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

                    StartTime=datetime.utcnow() - timedelta(days=7),

                    EndTime=datetime.utcnow(),

                    Period=86400,

                    Statistics=['Average']
                )

                if cpu_metrics["Datapoints"]:

                    cpu_avg = round(

                        sum(
                            d["Average"]
                            for d in cpu_metrics["Datapoints"]
                        ) / len(cpu_metrics["Datapoints"]),

                        2
                    )

            except:
                cpu_avg = 0

            # =====================================================
            # NETWORK IN
            # =====================================================

            network_in = 0

            try:

                network_metrics = cloudwatch.get_metric_statistics(

                    Namespace='AWS/EC2',

                    MetricName='NetworkIn',

                    Dimensions=[
                        {
                            'Name': 'InstanceId',
                            'Value': instance_id
                        }
                    ],

                    StartTime=datetime.utcnow() - timedelta(days=7),

                    EndTime=datetime.utcnow(),

                    Period=86400,

                    Statistics=['Average']
                )

                if network_metrics["Datapoints"]:

                    network_in = round(

                        sum(
                            d["Average"]
                            for d in network_metrics["Datapoints"]
                        ) / len(network_metrics["Datapoints"]),

                        2
                    )

            except:
                network_in = 0

            # =====================================================
            # NETWORK OUT
            # =====================================================

            network_out = 0

            try:

                network_metrics = cloudwatch.get_metric_statistics(

                    Namespace='AWS/EC2',

                    MetricName='NetworkOut',

                    Dimensions=[
                        {
                            'Name': 'InstanceId',
                            'Value': instance_id
                        }
                    ],

                    StartTime=datetime.utcnow() - timedelta(days=7),

                    EndTime=datetime.utcnow(),

                    Period=86400,

                    Statistics=['Average']
                )

                if network_metrics["Datapoints"]:

                    network_out = round(

                        sum(
                            d["Average"]
                            for d in network_metrics["Datapoints"]
                        ) / len(network_metrics["Datapoints"]),

                        2
                    )

            except:
                network_out = 0

            # =====================================================
            # RIGHTSIZING LOGIC
            # =====================================================

            recommendation = "Optimal"

            savings = "$0"

            utilization_status = "Healthy"

            if cpu_avg < 10:

                utilization_status = "Underutilized"

                if instance_type == "t3.small":

                    recommendation = "t3.micro"

                    savings = "$10/month"

                elif instance_type == "t3.medium":

                    recommendation = "t3.small"

                    savings = "$20/month"

            elif cpu_avg > 70:

                utilization_status = "High Usage"

                recommendation = "Scale Up"

            # =====================================================
            # EFFICIENCY SCORE
            # =====================================================

            efficiency_score = round(
                min(cpu_avg / 15, 10),
                2
            )

            # =====================================================
            # ESTIMATED COST
            # =====================================================

            estimated_cost = "$15"

            if "micro" in instance_type:
                estimated_cost = "$8"

            elif "medium" in instance_type:
                estimated_cost = "$30"

            elif "large" in instance_type:
                estimated_cost = "$60"

            # =====================================================
            # DATABASE SAVE
            # =====================================================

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

            # =====================================================
            # RESPONSE
            # =====================================================

            results.append({

                "instance_id": instance_id,

                "instance_type": instance_type,

                "state": state,

                "cpu_avg": cpu_avg,

                "network_in": network_in,

                "network_out": network_out,

                "utilization_status": utilization_status,

                "efficiency_score": efficiency_score,

                "estimated_cost": estimated_cost,

                "monthly_savings": savings,

                "recommendation": recommendation
            })

    db.commit()
    db.close()

    return {

        "total_instances": len(results),

        "instances": results
    }

# =========================================================
# COST ANALYSIS
# =========================================================

@app.get("/api/costs")
def get_aws_costs():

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

            services.append({

                "service": service,

                "cost": round(amount, 4)
            })

    services.sort(
        key=lambda x: x["cost"],
        reverse=True
    )

    return {
        "top_services": services[:10]
    }

# =========================================================
# SECURITY FINDINGS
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

    try:

        buckets = s3.list_buckets()

        for bucket in buckets["Buckets"]:

            bucket_name = bucket["Name"]

            try:

                acl = s3.get_bucket_acl(
                    Bucket=bucket_name
                )

                for grant in acl["Grants"]:

                    grantee = grant.get("Grantee", {})

                    uri = grantee.get("URI", "")

                    if "AllUsers" in uri:

                        findings.append({

                            "resource": bucket_name,

                            "issue": "Public S3 bucket detected",

                            "severity": "Critical"
                        })

            except:
                pass

    except:
        pass

    return {

        "total_findings": len(findings),

        "findings": findings
    }

# =========================================================
# AI INSIGHTS (OPTIMIZED)
# =========================================================

@app.get("/api/ai-insights")
def get_ai_insights():

    try:

        prompt = """
You are an AWS FinOps AI assistant.

Provide:
- 1 cost optimization tip
- 1 security recommendation
- 1 performance suggestion

Keep response very short and professional.
"""

        payload = {

            "model": OLLAMA_MODEL,

            "prompt": prompt,

            "stream": False,

            "options": {

                "temperature": 0.1,

                "num_predict": 60
            }
        }

        response = requests.post(

            OLLAMA_URL,

            json=payload,

            timeout=40
        )

        result = response.json()

        ai_response = result.get(
            "response",
            "No AI insights generated."
        )

        return {

            "ai_insights": ai_response
        }

    except Exception as e:

        return {

            "ai_insights": f"Ollama Error: {str(e)}"
        }

# =========================================================
# AI CHATOPS ASSISTANT (OPTIMIZED)
# =========================================================

@app.post("/api/chat")
def ai_chat(request: ChatRequest):

    try:

        prompt = f"""
You are an AWS Cloud AI assistant.

Question:
{request.question}

Provide concise AWS optimization advice.
"""

        payload = {

            "model": OLLAMA_MODEL,

            "prompt": prompt,

            "stream": False,

            "options": {

                "temperature": 0.1,

                "num_predict": 80
            }
        }

        response = requests.post(

            OLLAMA_URL,

            json=payload,

            timeout=40
        )

        result = response.json()

        answer = result.get(
            "response",
            "No AI response generated."
        )

        return {

            "question": request.question,

            "answer": answer
        }

    except Exception as e:

        return {

            "answer": f"AI Chat Error: {str(e)}"
        }