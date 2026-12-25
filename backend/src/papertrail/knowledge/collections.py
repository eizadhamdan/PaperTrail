import chromadb

from papertrail.config import CHROMA_PERSIST_DIR


def get_knowledge_collection():
    client = chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)
    return client.get_or_create_collection(name="knowledge_chunks")
