
import os

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database


# Load environment variables from the project's .env file.
load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "invocheck")

if not MONGODB_URI:
    raise RuntimeError(
        "MONGODB_URI is missing. Check your project's .env file."
    )

# Create a reusable MongoDB client.
client = MongoClient(
    MONGODB_URI,
    serverSelectionTimeoutMS=10000,
    connectTimeoutMS=10000,
    appname="InvoCheck",
)

# Select the InvoCheck database.
database: Database = client[MONGODB_DATABASE]


def get_database() -> Database:
    """Return the InvoCheck MongoDB database."""
    return database


def check_database_connection() -> bool:
    """Check whether MongoDB Atlas is reachable."""
    try:
        client.admin.command("ping")
        return True
    except Exception:
        return False


def close_database_connection() -> None:
    """Close the MongoDB client connection."""
    client.close()
