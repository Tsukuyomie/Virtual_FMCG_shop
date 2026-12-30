"""Settings, all overridable with environment variables."""
import os
from zoneinfo import ZoneInfo

DATABASE_URL = os.getenv("DATABASE_URL", "")
# The shop keeps its tables in a schema of its own, away from anything else in the database.
DB_SCHEMA = os.getenv("DB_SCHEMA", "pulse")
if not DB_SCHEMA.isidentifier():
    raise RuntimeError("DB_SCHEMA may contain only letters, digits and underscores.")
# Days of simulated history to create the first time the server starts.
HISTORY_DAYS = float(os.getenv("HISTORY_DAYS", "120"))

TIMEZONE = os.getenv("SHOP_TIMEZONE", "Asia/Kolkata")
TZ = ZoneInfo(TIMEZONE)

# Average customers on an ordinary weekday. 1000 is one every ~90 seconds.
ORDERS_PER_DAY = float(os.getenv("ORDERS_PER_DAY", "1000"))
RUN_SIMULATOR = os.getenv("RUN_SIMULATOR", "1") == "1"
# After the server has been asleep, fill in at most this many days of sales.
CATCHUP_DAYS = float(os.getenv("CATCHUP_DAYS", "14"))
# Comma-separated list of sites allowed to call the API.
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")
