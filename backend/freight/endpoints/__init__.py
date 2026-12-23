from ninja import Router

from freight.endpoints.get_contracts import router as get_contracts_router
from freight.endpoints.get_contracts_history import (
    router as get_contracts_history_router,
)
from freight.endpoints.get_contracts_history_csv import (
    router as get_contracts_history_csv_router,
)
from freight.endpoints.get_contracts_stats import (
    router as get_contracts_stats_router,
)
from freight.endpoints.get_freight_destinations import (
    router as get_freight_destinations_router,
)
from freight.endpoints.get_freight_popular_routes import (
    router as get_freight_popular_routes_router,
)
from freight.endpoints.get_freight_quote_options import (
    router as get_freight_quote_options_router,
)
from freight.endpoints.get_freight_quote import (
    router as get_freight_quote_router,
)
from freight.endpoints.get_freight_standard_routes import (
    router as get_freight_standard_routes_router,
)
from freight.endpoints.get_freight_systems import (
    router as get_freight_systems_router,
)
from freight.endpoints.manage import router as manage_router
from freight.endpoints.post_freight_discount_quote import (
    router as post_freight_discount_quote_router,
)
from freight.endpoints.get_character_statistics import (
    router as get_character_statistics_router,
)
from freight.endpoints.ships import router as ships_router

router = Router(tags=["Freight"])
router.add_router("", get_contracts_router)
router.add_router("contracts", get_contracts_history_router)
router.add_router("contracts", get_contracts_history_csv_router)
router.add_router("contracts", get_contracts_stats_router)
router.add_router("", get_character_statistics_router)
router.add_router("", manage_router)
router.add_router("", ships_router)
router.add_router("", get_freight_systems_router)
router.add_router("", get_freight_destinations_router)
router.add_router("", get_freight_quote_router)
router.add_router("", get_freight_quote_options_router)
router.add_router("", get_freight_standard_routes_router)
router.add_router("", get_freight_popular_routes_router)
router.add_router("", post_freight_discount_quote_router)

__all__ = ["router"]
