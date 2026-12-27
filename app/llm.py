# the one place where we create the llm.
# to switch to a paid model later, only this file and .env change.

import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

llm = ChatGroq(model=os.getenv("GROQ_MODEL"))
