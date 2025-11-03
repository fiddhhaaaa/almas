import datetime
import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app import models, crud
from app.services.forecast_service import ForecastService
from app.services.reorder_service import ReorderService


def seed_db(db):
    med = models.Medicine(
        medicine_name="ConsistencyMed",
        batch_no="C1",
        unit_price=2.0,
        safety_stock=4,
        lead_time_days=5,
        expiry_date=datetime.date(2099, 1, 1),
    )
    db.add(med)
    db.commit()
    db.refresh(med)

    stock = models.Stock(medicine_id=med.medicine_id, current_stock=3)
    db.add(stock)
    db.commit()

    sd = models.SalesData(medicine_id=med.medicine_id, quantity_sold=2, sales_date=datetime.date(2025, 11, 1))
    db.add(sd)
    db.commit()
    return med


class DummyModel:
    def predict(self, X, verbose=0):
        return np.array([[2.0]])


class DummyScaler:
    def transform(self, X):
        return np.array(X, dtype=float)

    def inverse_transform(self, X):
        return np.array(X, dtype=float)


def test_reorder_consistency():
    engine = create_engine("sqlite:///:memory:")
    TestingSessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    med = seed_db(db)

    # ForecastService setup
    fsvc = ForecastService(db)
    fsvc._load_model = lambda: True
    fsvc.model = DummyModel()
    fsvc._prepare_sales_data = lambda mid, time_steps=None: (np.array([[2.0, 2.0]]).reshape(1,2,1), DummyScaler(), False)

    # ReorderService setup
    rsvc = ReorderService(db)

    # Get reorder level from forecast service (via predict_demand)
    forecast_out = fsvc.predict_demand(med.medicine_id)
    assert "reorder_level" in forecast_out

    # Get reorder level from reorder service
    reorder_out = rsvc.calculate_ai_reorder_level(med.medicine_id)
    assert "reorder_level" in reorder_out

    assert int(forecast_out["reorder_level"]) == int(reorder_out["reorder_level"])
