"""The app: FastAPI API under /api plus the built SvelteKit PWA (SPEC section 3, component 7).

One Cloud Run service behind Identity-Aware Proxy. The API is the only reader of BigQuery for
the app and only touches marts.*, core.* and recaps.* (D11).
"""
