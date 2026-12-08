"""
Test environment: hermetic, no network.

These env vars are set BEFORE any app module is imported, and environment
variables take precedence over backend/.env in pydantic-settings — so tests
never call a real LLM or need a running Redis, whatever is in your .env.
"""
import os

os.environ["APP_ENV"]      = "development"
os.environ["LLM_PROVIDER"] = "none"          # template replies, no API calls
os.environ["REDIS_URL"]    = "memory://"     # in-memory session store
os.environ["API_KEYS"]     = '{"sk_test_key": "test_merchant"}'
