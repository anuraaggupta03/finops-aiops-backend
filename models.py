from sqlalchemy import Column, Integer, String, Float, DateTime
from datetime import datetime

from database import Base

# =========================
# RESOURCE TABLE
# =========================

class Resource(Base):

    __tablename__ = "resources"

    id = Column(Integer, primary_key=True, index=True)

    resource_id = Column(String)
    resource_type = Column(String)
    state = Column(String)

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )

# =========================
# COST TABLE
# =========================

class Cost(Base):

    __tablename__ = "costs"

    id = Column(Integer, primary_key=True, index=True)

    service_name = Column(String)

    cost = Column(Float)

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )

# =========================
# AI INSIGHTS TABLE
# =========================

class AIInsight(Base):

    __tablename__ = "ai_insights"

    id = Column(Integer, primary_key=True, index=True)

    insight = Column(String)

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )
