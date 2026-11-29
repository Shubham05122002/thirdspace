import os
from pymongo import MongoClient
from pymongo.server_api import ServerApi

uri = os.environ["MONGODB_URI"]

client = MongoClient(
    uri,
    server_api=ServerApi("1"),
    serverSelectionTimeoutMS=10000,
)

try:
    client.admin.command("ping")
    print("MongoDB connection successful!")
except Exception as e:
    print(type(e).__name__, e)
finally:
    client.close()