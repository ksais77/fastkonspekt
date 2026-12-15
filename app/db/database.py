import os
import psycopg

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://fastkonspekt:fastkonspekt@localhost:5432/fastkonspekt"
)


def get_connection():
    return psycopg.connect(DATABASE_URL)