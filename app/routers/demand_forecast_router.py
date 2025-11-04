from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from app import schemas, crud, database, auth
from app.services.forecast_service import ForecastService
from typing import Dict, List
from datetime import date, datetime, timedelta
import pandas as pd
import io
from calendar import monthrange

router = APIRouter(prefix="/demand-forecast", tags=["Demand Forecast"])

# Dependency for DB session
def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Dependency for current user
def get_current_user(db: Session = Depends(get_db), token: str = Depends(auth.oauth2_scheme)):
    return auth.get_current_user(db, token)

@router.post("/upload-sales-data", response_model=schemas.UploadPredictionResponse)
async def upload_sales_data_and_predict(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    Upload sales data CSV and get next month's demand predictions.
    CSV format: product name,week,Year,week_number,Total_Quantity
    """

    try:
        if not file.filename or not file.filename.endswith('.csv'):
            raise HTTPException(status_code=400, detail="Only CSV files are allowed")

        
        # Read CSV file
        contents = await file.read()
        df = pd.read_csv(io.StringIO(contents.decode('utf-8')))
        
        required_columns = ['product name', 'week', 'Year', 'week_number', 'Total_Quantity']
        if not all(col in df.columns for col in required_columns):
            raise HTTPException(
                status_code=400, 
                detail=f"CSV must contain columns: {', '.join(required_columns)}"
            )

        # Process data by product
        medicine_sales = {}
        for _, row in df.iterrows():
            product_name = row['product name']
            if product_name not in medicine_sales:
                medicine = crud.get_medicine_by_name(db, product_name)
                if not medicine:
                    continue
                medicine_sales[product_name] = []
            
            try:
                sale_date = datetime.strptime(f"{int(row['Year'])}-W{int(row['week_number'])}-1", "%Y-W%W-%w").date()
                medicine_sales[product_name].append({
                    'date': sale_date,
                    'quantity': int(row['Total_Quantity'])
                })
            except ValueError:
                continue

        # Generate predictions
        forecast_service = ForecastService(db)
        predictions = []
        next_month = (date.today().replace(day=1) + timedelta(days=32)).replace(day=1)
        
        for product_name, sales_data in medicine_sales.items():
            medicine = crud.get_medicine_by_name(db, product_name)
            if not medicine:
                # product not found in DB (shouldn't happen due to earlier check)
                continue

            # Persist uploaded sales rows for this medicine
            try:
                crud.update_sales_data(db, medicine.medicine_id, sales_data)
            except Exception as e:
                # log and skip this product
                print(f"Failed to persist sales for {product_name}: {e}")
                continue

            # Get prediction for next month
            pred = forecast_service.predict_next_month_demand(medicine.medicine_id)
            if not pred:
                # Prediction failed for this medicine
                print(f"Prediction failed for medicine {product_name}")
                continue

            # pred may be a dict (service returns dict) — extract numeric predicted_demand
            if isinstance(pred, dict):
                predicted_value = pred.get("predicted_demand")
            else:
                predicted_value = pred

            try:
                predicted_int = int(predicted_value) if predicted_value is not None else 0
            except Exception:
                predicted_int = 0

            predictions.append(schemas.UploadMedicinePrediction(
                product_name=product_name,
                predicted_demand=predicted_int,
                prediction_date=next_month
            ))

        if not predictions:
            raise HTTPException(status_code=404, detail="No valid predictions could be generated")

        return schemas.UploadPredictionResponse(
            predictions=predictions,
            message=f"Successfully generated predictions for {len(predictions)} products"
        )

    except HTTPException as e:
        # Preserve intended HTTP status codes
        raise e
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        # Log full traceback to console for debugging
        print(f"Error handling upload-sales-data: {e}\n{tb}")
        # Return a brief, non-empty error message back to client
        raise HTTPException(status_code=500, detail=f"Internal server error: {type(e).__name__}: {str(e)[:200]}")