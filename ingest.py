import json
import os
import shutil
import time
from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document

# Load env
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# Load data
with open("data/processed/incidents_clean.json", "r", encoding="utf-8") as f:
    incidents = json.load(f)

# Embeddings (MUST reuse same later)
embeddings = GoogleGenerativeAIEmbeddings(
    model="models/gemini-embedding-001",
    google_api_key=GOOGLE_API_KEY
)

# Build documents
docs = []
for item in incidents:
    docs.append(Document(
        page_content=item["symptoms"],
        metadata=item
    ))

# Deduplicate
seen = set()
unique_docs = []
for doc in docs:
    if doc.page_content not in seen:
        seen.add(doc.page_content)
        unique_docs.append(doc)

docs = unique_docs
print(f"[INFO] Unique docs: {len(docs)}")

# Reset DB
DB_PATH = "./chroma_db"
if os.path.exists(DB_PATH):
    shutil.rmtree(DB_PATH)

# Insert
vectorstore = Chroma.from_documents(
    documents=docs,
    embedding=embeddings,
    persist_directory=DB_PATH,
    collection_name="incidents"
)

print("[OK] DB created")