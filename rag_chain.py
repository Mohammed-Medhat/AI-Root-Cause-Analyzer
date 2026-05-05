from dotenv import load_dotenv
import os

from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain_chroma import Chroma

from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableLambda, RunnablePassthrough

# =========================
# 1. Load env
# =========================
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# =========================
# 2. Embeddings (SAME as ingest.py)
# =========================
embeddings = GoogleGenerativeAIEmbeddings(
    model="models/gemini-embedding-001",
    google_api_key=GOOGLE_API_KEY
)

# =========================
# 3. Load vector store
# =========================
vectorstore = Chroma(
    persist_directory="./chroma_db",
    embedding_function=embeddings,
    collection_name="incidents"
)

# =========================
# 4. Retriever
# =========================
retriever = vectorstore.as_retriever(search_kwargs={"k": 5})

# =========================
# 5. Format retrieved docs → context
# =========================
def format_docs(docs):
    formatted = []
    for d in docs:
        formatted.append(
            f"ID: {d.metadata.get('id')}\n"
            f"Symptoms: {d.page_content}\n"
            f"Root Cause: {d.metadata.get('root_cause')}\n"
            f"Fix: {d.metadata.get('fix')}"
        )
    return "\n\n".join(formatted)

# =========================
# 6. Prompt Template
# =========================
prompt = PromptTemplate(
    input_variables=["context", "question"],
    template="""
You are an expert DevOps/SRE root cause analyst.
Given the user's incident symptoms and similar past incidents from our knowledge base,
provide a structured analysis:

1. **Root Cause** — what is most likely wrong and why
2. **Confidence** — high / medium / low, with reasoning
3. **Recommended Fix** — specific, actionable steps
4. **Prevention** — how to prevent this in the future
5. **Similar Incidents** — reference the matched past incidents by ID

Past incidents for context:
{context}

Current incident symptoms:
{question}
"""
)

# =========================
# 7. LLM
# =========================
llm = ChatGoogleGenerativeAI(model="gemini-2.0-flash", temperature=0.2)

# =========================
# 8. Output parser
# =========================
output_parser = StrOutputParser()

# =========================
# 9. Build LCEL Chain
# =========================
rag_chain = (
    {
        "context": retriever | RunnableLambda(format_docs),
        "question": RunnablePassthrough()
    }
    | prompt
    | llm
    | output_parser
)

# =========================
# 10. Export function
# =========================
def analyze(symptoms: str) -> str:
    return rag_chain.invoke(symptoms)


# =========================
# 11. Test run
# =========================
if __name__ == "__main__":
    query = "adservice is slow, CPU usage very high, response time increasing"
    result = analyze(query)

    print("\n[FINAL RCA ANALYSIS]\n")
    print(result)