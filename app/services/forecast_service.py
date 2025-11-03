from sqlalchemy.orm import Session
from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional
import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler
import os
from app import models, schemas, crud
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)

class ForecastService:
    def __init__(self, db: Session):
        self.db = db
        self.model_path = "DemandForecast/saved models/best_lstm.keras"
        self.model = None
        self.scaler = None
        self.time_steps = 2  # Match training configuration
    
    def _load_model(self):
        """Load the trained LSTM model"""
        if self.model is None:
            try:
                from tensorflow.keras.models import load_model
            except Exception:
                logging.warning("TensorFlow not available in this environment; ML predictions will be disabled.")
                return False

            if os.path.exists(self.model_path):
                try:
                    self.model = load_model(self.model_path)
                except Exception as e:
                    logging.warning(f"Failed to load model at {self.model_path}: {e}")
                    return False
            else:
                logging.warning(f"Model not found at {self.model_path}")
                return False
        return True
    
    def _prepare_sales_data(self, medicine_id: int, time_steps: int = None) -> tuple:
        """Prepare sales data for prediction"""
        if time_steps is None:
            time_steps = self.time_steps
        
        # Get historical sales data for the medicine
        end_date = date.today()
        start_date = end_date - timedelta(days=90)  # Get last 3 months of data
        
        sales_data = crud.get_sales_data_by_date_range(self.db, start_date, end_date)
        
        # Filter by medicine_id and aggregate by day
        medicine_sales = [s for s in sales_data if s.medicine_id == medicine_id]
        
        if len(medicine_sales) == 0:
            return None, None, None
        
        # Create a daily aggregated dataframe
        sales_df = pd.DataFrame([{
            'date': sale.sales_date,
            'quantity': sale.quantity_sold
        } for sale in medicine_sales])
        
        sales_df = sales_df.groupby('date')['quantity'].sum().reset_index()
        sales_df = sales_df.sort_values('date')
        
        # If we don't have enough data points, pad with zeros or use average
        if len(sales_df) < time_steps:
            # Use average daily sales as fallback
            avg_daily = sales_df['quantity'].mean() if len(sales_df) > 0 else 1
            padded_data = [avg_daily] * time_steps
            return np.array([padded_data]), None, True
        
        # Get last time_steps data points
        recent_data = sales_df['quantity'].tail(time_steps).values
        
        # Normalize the data
        scaler = MinMaxScaler(feature_range=(0, 1))
        scaled_data = scaler.fit_transform(recent_data.reshape(-1, 1))
        
        # Reshape for LSTM input: (1, time_steps, 1)
        sequence = scaled_data.reshape(1, time_steps, 1)
        
        return sequence, scaler, False
    
    def predict_next_month_demand(self, medicine_id: int) -> Optional[Dict[str, Any]]:
        """Predict demand for the next month using LSTM model"""
        if not self._load_model():
            return None
        
        # Prepare input data
        sequence, scaler, is_fallback = self._prepare_sales_data(medicine_id)
        
        if sequence is None:
            return None
        # load medicine info for response
        medicine = crud.get_medicine(self.db, medicine_id)
        
        try:
            # Make prediction
            prediction = self.model.predict(sequence, verbose=0)
            
            # Inverse transform to get actual quantity
            if scaler:
                predicted_quantity = scaler.inverse_transform(prediction)[0, 0]
            else:
                predicted_quantity = float(prediction[0, 0])
            
            # Convert to monthly prediction
            monthly_prediction = max(0, int(predicted_quantity * 30))  # Assuming daily data
            
            # Calculate reorder level using shared CRUD helper
            reorder_info = crud.calculate_reorder_level(self.db, medicine_id)
            reorder_level = reorder_info["reorder_level"] if reorder_info else 0

            # Save prediction to database
            self.save_predictions(medicine_id, monthly_prediction, reorder_level)
            
            return {
                "medicine_id": medicine_id,
                "medicine_name": medicine.medicine_name if medicine else "",
                "predicted_demand": monthly_prediction,
                "reorder_level": reorder_level,
                "prediction_date": date.today(),
                "model_type": "LSTM",
                "is_fallback": is_fallback
            }
        except Exception as e:
            print(f"Error predicting demand for medicine {medicine_id}: {e}")
            return None

    def save_predictions(self, medicine_id: int, predicted_demand: Optional[int] = None, reorder_level: Optional[int] = None):
        """Save a prediction to the database.

        If predicted_demand or reorder_level are not supplied, attempt to compute them
        using the ML predictor and centralized CRUD helper.
        """
        if predicted_demand is None or reorder_level is None:
            prediction = self.predict_next_month_demand(medicine_id)
            if not prediction:
                return None
            predicted_demand = prediction.get("predicted_demand")
            reorder_level = prediction.get("reorder_level")

        prediction_data = schemas.PredictionCreate(
            medicine_id=medicine_id,
            predicted_demand=int(predicted_demand),
            reorder_level=int(reorder_level)
        )
        return crud.create_prediction(self.db, prediction_data)

    def predict_demand(self, medicine_id: int) -> Dict[str, Any]:
        """Predict demand for a given medicine and update reorder level in the database."""
        if not self._load_model():
            return {"error": "Model loading failed."}

        # Prepare sales data
        sales_data, scaler, _ = self._prepare_sales_data(medicine_id)
        if sales_data is None:
            return {"error": "No sales data available for this medicine."}

        # Ensure scaler/model are available
        if scaler is None or self.model is None:
            return {"error": "Model or scaler not available for prediction."}

        # Scale the data and make prediction
        scaled_data = scaler.transform(sales_data)
        scaled_data = np.reshape(scaled_data, (1, scaled_data.shape[0], scaled_data.shape[1]))
        predicted = self.model.predict(scaled_data)
        predicted_demand = scaler.inverse_transform(predicted).flatten()[0]

        # Calculate reorder level using central logic and persist it
        reorder_info = crud.calculate_reorder_level(self.db, medicine_id)
        reorder_level = int(reorder_info["reorder_level"]) if reorder_info else int(predicted_demand * 1.2)
        crud.update_reorder_level(self.db, medicine_id, reorder_level)

        # Determine trend vs last known actual (if available)
        last_actual = 0
        try:
            last_actual = int(sales_data.flatten()[-1])
        except Exception:
            last_actual = 0
        trend = "increasing" if predicted_demand > last_actual else "decreasing"

        return {
            "predicted_demand": int(predicted_demand),
            "reorder_level": reorder_level,
            "trend": trend
        }

    def generate_forecast_summary(self) -> Dict[str, Any]:
        """Generate forecast summary for all medicines"""
        medicines = crud.get_medicines(self.db)
        forecasts = []

        for medicine in medicines:
            prediction = self.predict_next_month_demand(medicine.medicine_id)
            if prediction:
                reorder_info = crud.calculate_reorder_level(self.db, medicine.medicine_id)
                stock = crud.get_stock(self.db, medicine.medicine_id)

                forecasts.append({
                    "medicine_id": medicine.medicine_id,
                    "medicine_name": medicine.medicine_name,
                    "predicted_demand": prediction["predicted_demand"],
                    "current_stock": stock.current_stock if stock else 0,
                    "reorder_level": reorder_info["reorder_level"] if reorder_info else 0,
                    "safety_stock": medicine.safety_stock,
                    "needs_reorder": reorder_info["needs_reorder"] if reorder_info else False,
                    "alert_priority": "critical" if reorder_info and reorder_info["needs_reorder"] else "normal"
                })

        return {
            "forecast_date": date.today(),
            "total_medicines": len(forecasts),
            "medicines_needing_reorder": sum(1 for f in forecasts if f["needs_reorder"]),
            "forecasts": forecasts
        }

    def update_all_predictions(self):
        """Update predictions for all medicines"""
        medicines = crud.get_medicines(self.db)
        updated = 0

        for medicine in medicines:
            try:
                self.save_predictions(medicine.medicine_id)
                updated += 1
            except Exception as e:
                print(f"Error updating prediction for {medicine.medicine_name}: {e}")

        return {"updated_count": updated, "total_medicines": len(medicines)}

    def analyze_demand_change(self, predicted_demand: int, previous_demand: int) -> str:
        if predicted_demand > previous_demand:
            return "increasing"
        elif predicted_demand < previous_demand:
            return "decreasing"
        else:
            return "stable"
