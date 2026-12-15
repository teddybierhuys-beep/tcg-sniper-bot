# Data sources and retailer access

Status of every external source. Update this file whenever a source is checked.
Nothing is marked "live" until an adapter has been tested against the real source.

| Source | Checked | Status | Plan |
|---|---|---|---|
| Cardmarket API | 2026-12-15 | Not accepting new API applications ([help page](https://help.cardmarket.com/en/cardmarket-api)) | Manual price entry; adapter interface ready for when access opens |
| eBay Marketplace Insights (sold items) | 2026-12-15 | Limited release, approved developers only ([overview](https://developer.ebay.com/api-docs/buy/marketplace-insights/overview.html)) | Manual sold-price entry; apply for access |
| eBay Browse API (active listings) | 2026-12-15 | Available with a free developer account | Asking prices + listing counts (Phase 4). Stored as *asking*, never as sales |
| Pokémon Center | 2026-12-15 | Strong anti-bot measures; cancels orders linked to resellers/bots | Manual-link workflow only. No scanning, no cart automation |
| Intertoys | not yet | Unverified (build environment could not reach the site) | Check robots.txt + terms before writing an adapter (Phase 3) |
| Other NL/EU shops (bol.com, Dreamland, ...) | not yet | Unverified | Same as above |
| Telegram Bot API | — | Open | Phase 7 |

## How to enable automatic scanning for a shop

1. Read the shop's terms of use and robots.txt. Only continue if automated reading of public
   product pages is allowed.
2. Shop Manager → edit the shop → fill in *Terms last checked on* and your notes.
3. Live Stock → Configure → choose "Public product page (schema.org data)", tick the
   confirmation and set an interval (minimum 5 minutes; 15–30 is sensible).
4. Click *Scan now*. If the page has no schema.org product data, or the shop blocks the
   request, the scanner says so and the shop stays on manual checks.
