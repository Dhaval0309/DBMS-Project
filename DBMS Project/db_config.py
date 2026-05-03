import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client, Client


# Load .env from the same directory as this file.
ENV_FILE = Path(__file__).with_name(".env")
load_dotenv(ENV_FILE)


class DatabaseConfigError(RuntimeError):
    """Raised when the Supabase connection settings are incomplete."""


SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")


def get_supabase_client() -> Client:
    """Create and return a Supabase client using the service-role key.

    The service-role key bypasses Row Level Security and is safe for
    server-side Flask operations where we trust every request that
    reaches the view function.
    """
    url = SUPABASE_URL
    key = SUPABASE_SERVICE_ROLE_KEY or SUPABASE_ANON_KEY

    if not url or not key:
        raise DatabaseConfigError(
            "Supabase settings are missing.  Set SUPABASE_URL and "
            "SUPABASE_SERVICE_ROLE_KEY (or SUPABASE_ANON_KEY) in your "
            "environment or .env file."
        )

    return create_client(url, key)
