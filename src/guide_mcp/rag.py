"""RAG indexer for the GUIDE Index/ folder using ChromaDB + sentence-transformers."""

import hashlib
from pathlib import Path

import chromadb
from chromadb.config import Settings


# Lazy-loaded embedding function to avoid slow import at server startup
_embedding_fn = None


def _get_embedding_fn():
    global _embedding_fn
    if _embedding_fn is None:
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
        _embedding_fn = SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
    return _embedding_fn


def _get_collection(notebook_path: Path):
    """Get or create the ChromaDB collection for the Index."""
    db_path = notebook_path / ".guide_rag"
    client = chromadb.PersistentClient(
        path=str(db_path),
        settings=Settings(anonymized_telemetry=False),
    )
    return client.get_or_create_collection(
        name="index",
        embedding_function=_get_embedding_fn(),
    )


def _doc_id(relative_path: str) -> str:
    """Generate a stable document ID from a relative path."""
    return hashlib.md5(relative_path.encode()).hexdigest()


def _chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Split text into overlapping chunks by character count.

    Tries to break on paragraph boundaries when possible.
    """
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    paragraphs = text.split("\n\n")
    current_chunk = ""

    for para in paragraphs:
        if len(current_chunk) + len(para) + 2 > chunk_size and current_chunk:
            chunks.append(current_chunk.strip())
            # Keep overlap from end of previous chunk
            if overlap > 0:
                current_chunk = current_chunk[-overlap:] + "\n\n" + para
            else:
                current_chunk = para
        else:
            current_chunk = current_chunk + "\n\n" + para if current_chunk else para

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks


def index_file(notebook_path: Path, relative_path: str) -> int:
    """Index a single markdown file into the RAG store.

    Splits the file into chunks and upserts them. Returns the number of chunks indexed.
    """
    full_path = notebook_path / relative_path
    if not full_path.exists() or not full_path.suffix == ".md":
        return 0

    content = full_path.read_text(encoding="utf-8")
    if not content.strip():
        return 0

    collection = _get_collection(notebook_path)
    chunks = _chunk_text(content)

    ids = []
    documents = []
    metadatas = []

    for i, chunk in enumerate(chunks):
        chunk_id = f"{_doc_id(relative_path)}_chunk_{i}"
        ids.append(chunk_id)
        documents.append(chunk)
        metadatas.append({
            "source": relative_path,
            "chunk_index": i,
            "total_chunks": len(chunks),
        })

    # Remove any old chunks for this file first
    _remove_file_chunks(collection, relative_path)

    collection.add(ids=ids, documents=documents, metadatas=metadatas)
    return len(chunks)


def _remove_file_chunks(collection, relative_path: str) -> None:
    """Remove all chunks for a given file from the collection."""
    try:
        results = collection.get(where={"source": relative_path})
        if results["ids"]:
            collection.delete(ids=results["ids"])
    except Exception:
        pass


def index_directory(notebook_path: Path, directory: str) -> tuple[int, int]:
    """Recursively index all markdown files in a directory.

    Returns (files_indexed, total_chunks).
    """
    dir_path = notebook_path / directory
    if not dir_path.exists():
        return 0, 0

    files_indexed = 0
    total_chunks = 0

    for md_file in dir_path.rglob("*.md"):
        relative = str(md_file.relative_to(notebook_path))
        chunks = index_file(notebook_path, relative)
        if chunks > 0:
            files_indexed += 1
            total_chunks += chunks

    return files_indexed, total_chunks


def search(notebook_path: Path, query: str, n_results: int = 5) -> list[dict]:
    """Search the RAG index with a natural language query.

    Returns a list of results, each with: source, chunk, distance, chunk_index.
    """
    collection = _get_collection(notebook_path)

    if collection.count() == 0:
        return []

    results = collection.query(
        query_texts=[query],
        n_results=min(n_results, collection.count()),
    )

    output = []
    for i in range(len(results["ids"][0])):
        output.append({
            "source": results["metadatas"][0][i]["source"],
            "chunk": results["documents"][0][i],
            "distance": results["distances"][0][i],
            "chunk_index": results["metadatas"][0][i]["chunk_index"],
        })

    return output


def get_stats(notebook_path: Path) -> dict:
    """Get stats about the RAG index."""
    collection = _get_collection(notebook_path)
    count = collection.count()

    # Count unique source files
    sources = set()
    if count > 0:
        all_meta = collection.get()
        for meta in all_meta["metadatas"]:
            sources.add(meta["source"])

    return {
        "total_chunks": count,
        "total_files": len(sources),
        "sources": sorted(sources),
    }
