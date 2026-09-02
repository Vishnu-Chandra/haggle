from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class GrowthActionExecuteRequest(BaseModel):
    confirm: bool = True
    custom_name: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class GrowthActionStatusUpdate(BaseModel):
    status: str  # REVIEWED | ACCEPTED | DISMISSED | COMPLETED
    model_config = ConfigDict(from_attributes=True)


class GrowthActionResponse(BaseModel):
    id: str
    merchant_id: Optional[str] = None
    merchant_name: Optional[str] = None
    commerce_id: Optional[str] = None
    type: str
    priority: str
    title: str
    summary: Optional[str] = None
    reason: Optional[str] = None
    status: str
    product_ids: List[str] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    recommendation: Dict[str, Any] = Field(default_factory=dict)
    estimated_impact: Optional[Dict[str, Any]] = None
    ai_explanation: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class GrowthActionSummary(BaseModel):
    total_actions: int
    high_priority: int
    bundle_opportunities: int
    margin_opportunities: int
    restock_alerts: int
    negotiation_opportunities: int
    estimated_revenue_potential: Optional[str] = None
    estimated_profit_potential: Optional[str] = None


class GrowthActionListResponse(BaseModel):
    merchant_id: Optional[str] = None
    commerce_id: Optional[str] = None
    summary: GrowthActionSummary
    actions: List[GrowthActionResponse]

    model_config = ConfigDict(from_attributes=True)
