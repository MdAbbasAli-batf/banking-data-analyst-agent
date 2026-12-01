"""Database access for the banking tools.

One job: run one predefined, parameterized SELECT as the read-only login.
The connection details come from .env, never from the code.
"""
import os

import pymssql
from dotenv import load_dotenv

load_dotenv()


def run_query(sql, params=()):
    """Run one SELECT and return the rows as a list of dicts."""
    connection = pymssql.connect(
        server=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        login_timeout=5,
        timeout=15,
    )
    try:
        cursor = connection.cursor(as_dict=True)
        cursor.execute(sql, params)
        return cursor.fetchall()
    finally:
        connection.close()
