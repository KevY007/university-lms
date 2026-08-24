"""Auth/JWT config read from .env via python-dotenv.

Consumed by app/core/settings.py (which re-exports these values) and the
auth stack. Deployment-critical vars (DATABASE_URL, SUPABASE_*, STORAGE_*)
are read directly via os.getenv at their point of use, not here.
"""

import os

from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "")
REFRESH_SECRET_KEY = os.getenv("REFRESH_SECRET_KEY", "")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_DAYS = int(os.getenv("ACCESS_TOKEN_EXPIRE_DAYS", "1"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "30"))
