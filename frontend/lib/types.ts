export type Schedule = {
  monitoring_start_at: string | null;
  auto_activate: boolean;
  status: "planned" | "active" | "paused";
  activated_at: string | null;
  notify_days_before: number;
  notes: string | null;
};

export type PokemonSet = {
  id: number; name: string; code: string; language: string; region: string | null;
  release_date: string | null; description: string | null;
  status: "announced" | "upcoming" | "released" | "archived";
  is_demo: boolean; own: boolean; editable: boolean; product_count: number; monitored_count: number; schedule: Schedule | null;
};

export type Category = { id: number; name: string; is_builtin: boolean };

export type LastCheck = { observed_at: string; stock_status: string; price_cents: number | null; source: string; is_demo: boolean };

export type Watchlist = {
  id: number; product_id: number; shop_id: number; shop_name: string; shop_monitoring_method: string;
  product_url: string | null; is_active: boolean; max_per_order: number | null; notes: string | null;
  last_check: LastCheck | null;
};

export type Identifier = { id: number; kind: string; value: string; shop_id: number | null; verified: boolean; own: boolean };

export type Product = {
  id: number; name: string; set_id: number | null; set_name: string | null; set_code: string | null;
  category_id: number | null; category_name: string | null; language: string; variant: string | null;
  image_url: string | null; release_date: string | null;
  target_price_cents: number | null; max_price_cents: number | null; expected_resale_cents: number | null;
  desired_quantity: number | null; max_quantity: number | null; priority: number;
  is_monitored: boolean; monitor_on_release: boolean; notes: string | null; is_demo: boolean;
  own: boolean; editable: boolean; // own: added by this business (private); editable: may change everything, not only the targets
  ean: string | null; product_code: string | null; identifiers: Identifier[]; watchlists: Watchlist[];
};

export type Restriction = {
  id: number; kind: string; max_quantity: number | null; description: string | null;
  source_url: string | null; verified_at: string | null;
};

export type Shop = {
  id: number; name: string; website: string; country: string; adapter_key: string | null;
  monitoring_method: "official_api" | "product_feed" | "public_page" | "manual" | "unsupported";
  connection_status: "unverified" | "active" | "paused" | "error" | "unsupported";
  terms_notes: string | null; terms_checked_at: string | null; last_successful_scan_at: string | null;
  last_error: string | null; is_demo: boolean; restrictions: Restriction[]; watched_products: number;
  automation_permitted?: boolean; scan_interval_minutes?: number;
  default_shipping_cents: number | null; free_shipping_from_cents: number | null;
};

// GET /api/search: products that fit a description in someone's own words
/** What the app makes of a pasted link, before following it. */
export type FollowItem = {
  url: string; shop: string | null; state: "automatic" | "stopped" | "manual" | "refused" | "unknown"; explanation: string;
  name: string | null; language: string; followed_as: string | null; can_enable: boolean;
};
export type FollowResult = { product_id: number; product: string; shop: string; already: boolean; replaced: boolean; state: FollowItem["state"]; explanation: string };

export type SearchResult = {
  understood: { word: string; found: string }[]; unknown: string[]; missing: string[]; total: number;
  products: {
    id: number; name: string; language: string; variant: string | null; set_name: string | null; category_name: string | null;
    is_demo: boolean; strong: boolean; matched: { word: string; found: string }[];
    shops: { shop: string; url: string | null; status: string | null; price_cents: number | null; seen_at: string | null }[];
    available: { shop: string; url: string }[];   // pages the app already checks, not followed yet
  }[];
  pages: { id: number; url: string; name: string; shop: string; strong: boolean }[];
};

export type MatchResult = {
  product_id: number; product_name: string; method: string; confidence: string;
  score: number; needs_review: boolean; reason: string;
};

export type Release = {
  set_id: number; name: string; code: string; language: string; region: string | null;
  release_date: string; days_until: number; status: string; is_demo: boolean;
  schedule: Schedule | null; release_soon: boolean;
  products: {
    id: number; name: string; language: string; variant: string | null; category: string | null;
    target_price_cents: number | null; max_price_cents: number | null; max_quantity: number | null;
    is_monitored: boolean; monitor_on_release: boolean; own: boolean;
    shops: { watch_id: number; shop: string; is_active: boolean }[];
  }[];
};

export const LANGUAGES = ["EN", "NL", "DE", "FR", "IT", "ES", "JP", "KR", "CN"];

export type PriceStats = {
  count: number; average_cents: number; median_cents: number; lowest_cents: number; highest_cents: number;
  p25_cents: number; p75_cents: number; volatility_pct: number | null;
};

export type MarketSummary = {
  window_days: number; completed_sales: PriceStats | null; asking: PriceStats | null; sources: string[];
  last_observation_at: string | null; has_unverified: boolean; includes_demo: boolean;
  latest_listing_stats: { source: string; observed_at: string; listing_count: number; lowest_cents: number | null;
    highest_cents: number | null; median_cents: number | null; match_confidence: string } | null;
};

export type ProfitResult = {
  inputs: Record<string, number>; total_purchase_cost_cents: number; gross_revenue_cents: number;
  marketplace_fees_cents: number; payment_fees_cents: number; outbound_shipping_cents: number; packaging_cents: number;
  other_costs_cents: number; total_selling_costs_cents: number; profit_before_tax_cents: number; tax_cents: number;
  net_profit_cents: number; net_profit_per_unit_cents: number; margin_pct: number | null; roi_pct: number | null;
  break_even_resale_cents: number | null;
};

export type Opportunity = {
  product_id: number; product: string; language: string; is_demo: boolean; score: number;
  status: "excellent" | "interesting" | "neutral" | "risky" | "not_profitable" | "insufficient_data"; status_label: string;
  purchase: { price_cents: number; shop: string | null; shop_id: number | null; observed_at: string | null; actual: boolean; basis: string } | null;
  market: MarketSummary;
  scenarios: ({ basis: string; from_market: boolean } & Record<"conservative" | "normal" | "optimistic", ProfitResult>) | null;
  components: { key: string; label: string; max: number; score: number; reason: string; has_data: boolean }[];
  notes: string[];
};

export type AppSettings = {
  currency: string; country: string; timezone: string; theme: "dark" | "light";
  marketplace_fee_pct: number; payment_fee_pct: number; payment_fee_fixed_cents: number; outbound_shipping_cents: number;
  packaging_cents: number; other_costs_cents: number; tax_pct: number;
  min_profit_cents: number; min_margin_pct: number; min_roi_pct: number;
  whatnot_commission_pct: number; whatnot_processing_pct: number; whatnot_processing_fixed_cents: number;
};

export type PurchaseCheck = { key: string; label: string; ok: boolean; blocking: boolean; detail: string };

export type PurchaseStatus = "detected" | "evaluating" | "ready_for_review" | "cart_prepared" | "user_confirmed" | "ordered" | "failed" | "cancelled";

export type Purchase = {
  id: number; product_id: number; product: string; language: string; shop_id: number; shop: string;
  acquisition_plan_id: number | null; quantity: number; unit_price_cents: number | null; shipping_cents: number;
  total_cents: number | null; expected_profit_cents: number | null; opportunity_score: number | null;
  product_url: string | null; status: PurchaseStatus; checks: PurchaseCheck[]; checked_at: string | null;
  user_confirmed: boolean; confirmed_at: string | null; ordered_at: string | null; order_reference: string | null;
  status_note: string | null; is_demo: boolean; created_at: string; confirmed?: boolean;
};

export type PurchaseHistoryRow = {
  id: number; preparation_id: number | null; product_id: number; product: string; shop_id: number | null; shop: string | null;
  quantity: number; unit_price_cents: number; shipping_cents: number; total_cents: number;
  order_reference: string | null; ordered_at: string; is_demo: boolean;
};

export type BudgetAllocationRow = {
  id: number; scope: "set" | "product" | "shop"; scope_id: number; name: string | null; limit_cents: number;
  used_cents: number; remaining_cents: number; notes: string | null;
};

export type Budget = {
  total_cents: number | null; reserved_cents: number; spent_cents: number; remaining_cents: number | null;
  max_purchase_cents: number | null; allocations: BudgetAllocationRow[];
};

export type PlanLine = {
  shop_id: number; shop: string; quantity: number; unit_price_cents: number; shipping_cents: number; line_total_cents: number;
  limit_quantity: number | null; limit_reason: string | null; is_demo?: boolean; notes?: string[];
  id?: number; confirmed_quantity?: number;
};

export type PlanSummary = {
  requested: number; planned_units: number; shortfall: number; shops_used: number; subtotal_cents: number;
  shipping_cents: number; total_cents: number; avg_unit_cost_cents: number | null; expected_profit_cents: number | null;
  expected_roi_pct: number | null; profit_basis: string; budget_remaining_cents: number | null;
  excluded: { shop_id: number; shop: string; reason: string }[]; warnings: string[]; includes_demo: boolean;
};

export type PlanPreview = { product_id: number; product: string; strategy: "cheapest" | "fewest_shops"; lines: PlanLine[]; summary: PlanSummary };

export type SavedPlan = {
  id: number; product_id: number; product: string; desired_quantity: number; strategy: string;
  status: "draft" | "confirmed" | "cancelled"; summary: PlanSummary; notes: string | null; created_at: string; lines: PlanLine[];
};

export type Quote = {
  id: number; supplier_id: number; product_id: number | null; product: string | null; description: string;
  unit_price_cents: number; minimum_quantity: number | null; shipping_cents: number | null; valid_until: string | null;
  received_at: string | null; expired: boolean; resale_permitted: boolean | null; notes: string | null;
};

export type Supplier = {
  id: number; name: string; website: string | null; country: string | null; contact_email: string | null;
  contact_phone: string | null; business_requirements: string | null; product_categories: string | null;
  minimum_order: string | null; shipping_conditions: string | null;
  status: "lead" | "contacted" | "applied" | "approved" | "rejected"; verified: boolean; source_url: string | null;
  last_verified_at: string | null; notes: string | null; quotes: Quote[];
};

export type SourceComparison = {
  product_id: number; product: string; quantity: number; retail: PlanPreview;
  quotes: { quote_id: number; supplier_id: number; supplier: string; supplier_status: string; verified: boolean; description: string;
    units: number; unit_price_cents: number; shipping_cents: number | null; total_cents: number; avg_unit_cost_cents: number;
    expected_profit_cents: number | null; valid_until: string | null; usable: boolean; problems: string[] }[];
  cheapest: { source: string; avg_unit_cost_cents: number; text: string } | null;
};

export type SaleRow = {
  id: number; quantity: number; sale_price_cents: number; platform: string; fees_cents: number; shipping_cost_cents: number;
  other_costs_cents: number; sold_at: string; reference: string | null; notes: string | null; is_demo: boolean;
  revenue_cents: number; selling_costs_cents: number; cost_basis_cents: number; profit_cents: number;
};

export type Lot = {
  id: number; product_id: number; product: string; language: string; shop_id: number | null; shop: string | null;
  source: "app" | "manual"; preparation_id: number | null; quantity: number; sold: number; remaining: number;
  unit_price_cents: number; shipping_cents: number; total_cents: number; unit_cost_cents: number; cost_on_hand_cents: number;
  unit_value_cents: number | null; value_basis: "market" | "estimate" | "unknown"; value_basis_text: string;
  market_value_cents: number | null; unrealized_profit_cents: number | null; realized_profit_cents: number; revenue_cents: number;
  ordered_at: string; order_reference: string | null; location: string | null; notes: string | null; is_demo: boolean;
  sales: SaleRow[];
};

export type InventoryData = {
  summary: {
    lots: number; units_on_hand: number; units_sold: number; cost_on_hand_cents: number; market_value_cents: number | null;
    unrealized_profit_cents: number | null; units_valued_by_market: number; units_valued_by_estimate: number;
    units_without_value: number; revenue_cents: number; realized_profit_cents: number; includes_demo: boolean;
  };
  lots: Lot[];
};

export type Deal = {
  id: number; product_id: number; product: string; language: string; shop_id: number | null; shop: string | null;
  preparation_id: number | null; decision: "bought" | "skipped" | "watching"; reason: string | null; decided_at: string;
  score: number | null; status: string | null; buy_price_cents: number | null; expected_resale_cents: number | null;
  expected_profit_cents: number | null; market_median_cents: number | null; resale_from_market: boolean; is_demo: boolean;
  retro: {
    market_median_now_cents: number | null; median_change_pct: number | null; units_bought?: number; units_sold?: number;
    realized_profit_cents?: number | null; realized_per_unit_cents?: number | null; vs_expected_per_unit_cents?: number;
    hypothetical_profit_per_unit_cents?: number;
  };
};

export type DealsData = {
  summary: { total: number; bought: number; skipped: number; watching: number; realized_profit_cents: number | null;
    avg_vs_expected_per_unit_cents: number | null; deals_with_results: number };
  deals: Deal[];
};
