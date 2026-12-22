"""Import every model so Alembic and the app see the full schema."""
from app.models.workspace import SharedOrOwn, TenantScoped, Workspace  # noqa: F401
from app.models.catalog import (  # noqa: F401
    PLAN_FIELDS, PokemonSet, Product, ProductCategory, ProductIdentifier, ProductPlan, SetStatus,
)
from app.models.monitoring import (  # noqa: F401
    DiscoveredPage, Notification, PriceHistory, PriceKind, ScannerLog, ScanResult, StockSnapshot, StockStatus,
)
from app.models.settings import UserSettings  # noqa: F401
from app.models.shop import ConnectionStatus, MonitoringMethod, Shop, ShopRestriction  # noqa: F401
from app.models.user import LoginLink, TermsAcceptance, User, UserSession  # noqa: F401
from app.models.planning import ProductWatchlist, ReleaseSchedule, ScheduleStatus  # noqa: F401
from app.models.market import MarketListingStats, MarketPriceKind, MarketSale, MatchConfidence  # noqa: F401
from app.models.purchasing import (  # noqa: F401
    ACTIVE_STATUSES, RESERVING_STATUSES, AcquisitionPlan, AcquisitionPlanLine, BudgetAllocation, BudgetScope, PlanStatus,
    PurchaseHistory, PurchasePreparation, PurchaseStatus, SupplierLead, SupplierQuote, SupplierStatus,
)
from app.models.inventory import DealDecision, DealRecord, SaleRecord  # noqa: F401
from app.models.whatnot import (  # noqa: F401
    WhatnotConnection, WhatnotItemState, WhatnotLink, WhatnotListing, WhatnotOrderItem,
)
from app.models.platforms import SalesPlatform  # noqa: F401
from app.models.feedback import Feedback  # noqa: F401
from app.models.waitlist import WaitlistEntry  # noqa: F401
