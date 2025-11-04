# ==================== schemas.py ====================
from pydantic import BaseModel, EmailStr
from typing import List, Dict, Optional
from datetime import date, datetime
from decimal import Decimal
from enum import Enum

# User Schemas
class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr
    access_token: str
    token_type: str = "bearer"

    class Config:
        from_attributes = True

class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None


# Medicine Schemas
class MedicineCreate(BaseModel):
    medicine_name: str
    batch_no: str
    unit_price: Decimal
    safety_stock: int
    lead_time_days: int
    expiry_date: date
    initial_stock: Optional[int] = 0

class MedicineUpdate(BaseModel):
    medicine_name: Optional[str] = None
    batch_no: Optional[str] = None
    unit_price: Optional[Decimal] = None
    safety_stock: Optional[int] = None
    lead_time_days: Optional[int] = None
    expiry_date: Optional[date] = None

class MedicineResponse(BaseModel):
    medicine_id: int
    medicine_name: str
    batch_no: str
    unit_price: Decimal
    safety_stock: int
    lead_time_days: int
    expiry_date: date
    created_at: datetime

    class Config:
        from_attributes = True


# Stock Schemas
class StockCreate(BaseModel):
    medicine_id: int
    current_stock: int

class StockUpdate(BaseModel):
    current_stock: int

class StockAdjustment(BaseModel):
    adjustment: int
    reason: str

class StockResponse(BaseModel):
    stock_id: int
    medicine_id: int
    current_stock: int
    last_updated: datetime

    class Config:
        from_attributes = True


# Sales Data Schemas
class SalesDataCreate(BaseModel):
    medicine_id: int
    quantity_sold: int
    sales_date: date

class SalesDataResponse(BaseModel):
    sales_id: int
    medicine_id: int
    quantity_sold: int
    sales_date: date

    class Config:
        from_attributes = True


# Prediction Schemas (DB)
class PredictionCreate(BaseModel):
    medicine_id: int
    predicted_demand: int
    reorder_level: int

class DBPredictionResponse(BaseModel):
    prediction_id: int
    medicine_id: int
    predicted_demand: int
    reorder_level: int
    prediction_date: date

    class Config:
        from_attributes = True


# Alert Schemas
class AlertTypeEnum(str, Enum):
    low_stock = "low_stock"
    expiry = "expiry"

class AlertCreate(BaseModel):
    medicine_id: int
    alert_type: AlertTypeEnum
    alert_message: str

class AlertResponse(BaseModel):
    alert_id: int
    medicine_id: int
    alert_type: AlertTypeEnum
    alert_message: str
    alert_date: datetime

    class Config:
        from_attributes = True


# Combined response for dashboard
class MedicineWithStock(BaseModel):
    medicine_id: int
    medicine_name: str
    batch_no: str
    unit_price: Decimal
    safety_stock: int
    lead_time_days: int
    expiry_date: date
    current_stock: int
    last_updated: datetime

    class Config:
        from_attributes = True


# Forecast Schemas
class ForecastResponse(BaseModel):
    medicine_id: int
    medicine_name: str
    predicted_demand: int
    prediction_date: date
    model_type: str
    is_fallback: bool
    
    model_config = {
        'protected_namespaces': ()
    }

class ReorderInfo(BaseModel):
    medicine_id: int
    medicine_name: str
    current_stock: int
    predicted_demand: int
    safety_stock: int
    reorder_level: int
    lead_time_days: int
    needs_reorder: bool

class ForecastSummary(BaseModel):
    forecast_date: date
    total_medicines: int
    medicines_needing_reorder: int
    forecasts: List[Dict]

