import json
import os
import time
from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
from langchain_core.documents import Document

# =========================
# 1. Load env
# =========================
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = "incidents"
VECTOR_SIZE = 3072  # gemini-embedding-001 output dimension

# =========================
# 2. Load data
# =========================
with open("data/processed/incidents_clean.json", "r", encoding="utf-8") as f:
    incidents = json.load(f)

# =========================
# 3. Embeddings
# =========================
embeddings = GoogleGenerativeAIEmbeddings(
    model="models/gemini-embedding-001",
    google_api_key=GOOGLE_API_KEY
)

# =========================
# 4. Build documents
# =========================
docs = []
for item in incidents:
    docs.append(Document(
        page_content=item["symptoms"],
        metadata=item
    ))

# Deduplicate by content
seen = set()
unique_docs = []
for doc in docs:
    if doc.page_content not in seen:
        seen.add(doc.page_content)
        unique_docs.append(doc)

docs = unique_docs
print(f"[INFO] Unique docs to ingest: {len(docs)}")

# =========================
# 5. Connect to Qdrant Cloud
# =========================
client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY,
)

# Recreate collection (fresh ingest)
if client.collection_exists(COLLECTION_NAME):
    client.delete_collection(COLLECTION_NAME)
    print(f"[INFO] Deleted existing collection '{COLLECTION_NAME}'")

client.create_collection(
    collection_name=COLLECTION_NAME,
    vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
)
print(f"[INFO] Created collection '{COLLECTION_NAME}'")

# =========================
# 6. Ingest documents (batched to avoid rate limits)
# =========================
BATCH_SIZE = 20

vectorstore = QdrantVectorStore(
    client=client,
    collection_name=COLLECTION_NAME,
    embedding=embeddings,
)

for i in range(0, len(docs), BATCH_SIZE):
    batch = docs[i : i + BATCH_SIZE]
    vectorstore.add_documents(batch)
    print(f"[INFO] Ingested batch {i // BATCH_SIZE + 1} ({len(batch)} docs)")
    if i + BATCH_SIZE < len(docs):
        time.sleep(1)  # respect Gemini embedding rate limit

print(f"[OK] Ingested {len(docs)} documents into Qdrant Cloud collection '{COLLECTION_NAME}'")