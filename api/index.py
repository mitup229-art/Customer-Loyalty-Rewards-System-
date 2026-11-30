# Vercel serverless entry point
# Vercel looks for the ASGI app object in this file.
from app.main import app  # noqa: F401 — re-exported for Vercel
