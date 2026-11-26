import os
import hashlib
import chromadb

from pathlib import Path
from chromadb.config import Settings
from google import genai
from google.genai import types
from langchain_text_splitters import RecursiveCharacterTextSplitter


# =====================================
# Configuration
# =====================================

KNOWLEDGE_DIR = Path("/opt/aiops/knowledge")

VECTOR_DB = "/opt/aiops/vector_db"

EMBEDDING_MODEL = os.getenv(
    "GEMINI_EMBEDDING_MODEL",
    "gemini-embedding-001"
)


# =====================================
# Gemini Client
# =====================================

client = genai.Client(
    api_key=os.environ["GEMINI_API_KEY"],
    http_options=types.HttpOptions(
        timeout=60000
    )
)


# =====================================
# ChromaDB Client
# =====================================

db = chromadb.PersistentClient(
    path=VECTOR_DB,
    settings=Settings(
        anonymized_telemetry=False
    )
)


# =====================================
# Vector Collection
# =====================================

collection = db.get_or_create_collection(
    name="aiops_knowledge",
    metadata={"hnsw:space": "cosine"},
    embedding_function=None
)


# =====================================
# Document Splitter
# =====================================

splitter = RecursiveCharacterTextSplitter(
    chunk_size=800,
    chunk_overlap=100
)


# =====================================
# Generate Gemini Embeddings
# =====================================

def get_embedding(text, task_type):

    response = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=text,
        config=types.EmbedContentConfig(
            task_type=task_type
        )
    )

    return response.embeddings[0].values


# =====================================
# Ingest Knowledge Documents
# =====================================

def ingest_documents():

    files = list(KNOWLEDGE_DIR.glob("*.txt"))

    if not files:

        print("No knowledge documents found")

        return

    for file in files:

        print(f"Processing: {file.name}")

        content = file.read_text(
            encoding="utf-8"
        )

        chunks = splitter.split_text(content)

        if not chunks:
            continue

        ids = []
        embeddings = []
        documents = []
        metadatas = []

        for index, chunk in enumerate(chunks):

            document_id = hashlib.sha256(
                f"{file.name}-{index}-{chunk}".encode()
            ).hexdigest()

            embedding = get_embedding(
                chunk,
                "RETRIEVAL_DOCUMENT"
            )

            ids.append(document_id)

            embeddings.append(embedding)

            documents.append(chunk)

            metadatas.append({
                "source": file.name,
                "chunk": index
            })

            print(f"Embedded chunk: {index + 1}")

        old_ids = collection.get(
            where={"source": file.name}
        )["ids"]

        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas
        )

        stale_ids = list(
            set(old_ids) - set(ids)
        )

        if stale_ids:

            collection.delete(
                ids=stale_ids
            )

        print(f"Stored {len(chunks)} chunks")

    print("Knowledge ingestion completed")

    print("Total chunks:", collection.count())


# =====================================
# RAG Similarity Search
# =====================================

def search_knowledge(query, top_k=3):

    count = collection.count()

    if count == 0:

        return "Knowledge base is empty"

    embedding = get_embedding(
        query,
        "RETRIEVAL_QUERY"
    )

    results = collection.query(
        query_embeddings=[embedding],
        n_results=min(top_k, count),
        include=[
            "documents",
            "metadatas",
            "distances"
        ]
    )

    context = []

    for document, metadata in zip(
        results["documents"][0],
        results["metadatas"][0]
    ):

        context.append(
            f"Source: {metadata['source']}\n"
            f"{document}"
        )

    return "\n\n".join(context)


# =====================================
# Manual Testing
# =====================================

if __name__ == "__main__":

    ingest_documents()

    print("\n============================")
    print("RAG SEARCH TEST")
    print("============================")

    query = "NginxDown critical nginx service stopped"

    print(search_knowledge(query))
