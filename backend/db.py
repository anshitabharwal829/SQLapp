# DATABASE

import os
from dotenv import load_dotenv
from langchain_community.utilities import SQLDatabase

load_dotenv()

def get_db():
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    host = os.getenv("DB_HOST")
    name = os.getenv("DB_NAME")
    return SQLDatabase.from_uri(f"mysql+pymysql://{user}:{password}@{host}/{name}")
