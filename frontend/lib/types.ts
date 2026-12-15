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
  is_demo: boolean; product_count: number; monitored_count: number; schedule: Schedule | null;
};

export type Category = { id: number; name: string; is_builtin: boolean };

export type LastCheck = { observed_at: string; stock_status: string; price_cents: number | null; source: string; is_demo: boolean };

export type Watchlist = {
  id: number; product_id: number; shop_id: number; shop_name: string; shop_monitoring_method: string;
  product_url: string | null; is_active: boolean; max_per_order: number | null; notes: string | null;
  last_check: LastCheck | null;
};

export type Identifier = { id: number; kind: string; value: string; shop_id: number | null; verified: boolean };

export type Product = {
  id: number; name: string; set_id: number | null; set_name: string | null; set_code: string | null;
  category_id: number | null; category_name: string | null; language: string; variant: string | null;
  image_url: string | null; release_date: string | null;
  target_price_cents: number | null; max_price_cents: number | null; expected_resale_cents: number | null;
  desired_quantity: number | null; max_quantity: number | null; priority: number;
  is_monitored: boolean; monitor_on_release: boolean; notes: string | null; is_demo: boolean;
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
    is_monitored: boolean; monitor_on_release: boolean;
    shops: { watch_id: number; shop: string; is_active: boolean }[];
  }[];
};

export const LANGUAGES = ["EN", "NL", "DE", "FR", "IT", "ES", "JP", "KR", "CN"];
