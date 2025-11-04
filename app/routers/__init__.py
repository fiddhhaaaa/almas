from .auth_router import router as auth_router
from .dashboard_router import router as dashboard_router
from .medicine_router import router as medicine_router
from .inventory_router import router as inventory_router
from .alerts_router import router as alerts_router
from .user_router import router as user_router
from .stock_router import router as stock_router
from .demand_forecast_router import router as demand_forecast_router

# Export the routers directly
__all__ = [
    "auth_router",
    "dashboard_router",
    "medicine_router",
    "inventory_router",
    "alerts_router",
    "user_router",
    "stock_router",
    "demand_forecast_router"
]

__all__ = [
    'auth_router',
    'dashboard_router',
    'medicine_router',
    'inventory_router',
    'alerts_router',
    'user_router',
    'stock_router',
    'demand_forecast_router'
]