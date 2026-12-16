# Whatnot connection (read-only)

Simple mode has a "Koppel Whatnot" card. The seller pastes a personal access token from
https://www.whatnot.com/dashboard/developer?tab=tokens with the scopes `read:orders` and `read:inventory`.

- The token is checked against the Seller API, stored encrypted (key derived from `SECRET_KEY`) and never
  returned to the browser. Changing `SECRET_KEY` means connecting again.
- Every 15 minutes (and on "Nu ophalen") the app reads products/variants (shown as "Wat staat er op Whatnot")
  and orders of the last 90 days (first run) or 14 days before the previous run.
- Paid orders (`pending_fulfillment`, `completed`) are booked as sales on the app's own purchase lots, oldest
  first. Fees are an estimate from the Whatnot fee settings (the API has no fee data). Cancelled/failed
  orders remove the booked sale again. Non-EUR orders are not booked.
- A Whatnot product is matched to an app product by a saved link or an exactly equal name; otherwise it
  waits under "Even helpen" until the seller picks the product once.
- The app never writes to Whatnot.

Code: `backend/app/services/whatnot_sync.py`, `backend/app/api/whatnot.py`, `frontend/components/simple/WhatnotCard.tsx`.
