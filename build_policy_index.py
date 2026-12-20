from pathlib import Path
import re
from typing import Dict, List
import chromadb
from sentence_transformers import SentenceTransformer


PERSIST_DIR = Path("./chroma_policy_db")
COLLECTION_NAME = "roshni_policies"
EMBED_MODEL = "all-MiniLM-L6-v2"


def find_knowledge_base_dir() -> Path:
    for p in Path(".").rglob("knowledge_base"):
        if p.is_dir() and list(p.glob("*.md")):
            return p
    raise FileNotFoundError("knowledge_base folder with .md files not found.")


def split_markdown_sections(text: str, filename: str) -> List[Dict[str, str]]:
    lines = text.splitlines()
    current_heading = filename
    blocks: List[Dict[str, str]] = []
    buf: List[str] = []

    def flush() -> None:
        content = "\n".join(buf).strip()
        if content:
            blocks.append({"heading": current_heading, "content": content})
        buf.clear()

    for line in lines:
        if re.match(r"^(#{1,4})\s+(.+)$", line.strip()):
            flush()
            current_heading = re.sub(r"^#{1,4}\s+", "", line.strip()).strip()
            buf.append(line.strip())
        else:
            buf.append(line)

    flush()
    return blocks


def split_preserving_tables(block_text: str, max_chars: int = 750) -> List[str]:
    lines = block_text.splitlines()
    units: List[str] = []
    table_buf: List[str] = []
    para_buf: List[str] = []

    def flush_para() -> None:
        txt = "\n".join(para_buf).strip()
        if txt:
            units.append(txt)
        para_buf.clear()

    def flush_table() -> None:
        if not table_buf:
            return
        has_header = (
            len(table_buf) >= 2
            and set(table_buf[1].replace("|", "").replace("-", "").replace(":", "").strip()) == set()
        )
        header_lines = table_buf[:2] if has_header else []
        rows = table_buf[2:] if has_header else table_buf
        cur = "\n".join(header_lines).strip()
        for row in rows:
            candidate = f"{cur}\n{row}".strip() if cur else row
            if len(candidate) > max_chars and cur:
                units.append(cur)
                cur = (
                    f"{cur.splitlines()[0]}\n{cur.splitlines()[1]}\n{row}"
                    if has_header and len(cur.splitlines()) >= 2
                    else row
                )
            else:
                cur = candidate
        if cur:
            units.append(cur)
        table_buf.clear()

    for line in lines:
        if line.strip().startswith("|"):
            flush_para()
            table_buf.append(line.rstrip())
        else:
            flush_table()
            if line.strip() == "":
                flush_para()
            else:
                para_buf.append(line.rstrip())

    flush_para()
    flush_table()
    return units


def chunk_policy_documents(
    target_min: int = 500,
    target_max: int = 800,
    overlap_chars: int = 100,
) -> List[Dict]:
    kb_dir = find_knowledge_base_dir()
    md_files = sorted(kb_dir.glob("*.md"))
    raw_chunks: List[Dict] = []

    for md_path in md_files:
        raw_text = md_path.read_text(encoding="utf-8", errors="ignore")
        sections = split_markdown_sections(raw_text, md_path.name)
        idx = 0
        current_chunk = ""
        current_heading = md_path.name

        for sec in sections:
            heading = sec["heading"]
            units = split_preserving_tables(sec["content"], max_chars=target_max)

            for unit in units:
                if not current_chunk:
                    current_chunk = unit
                    current_heading = heading
                elif len(current_chunk) + 2 + len(unit) <= target_max:
                    current_chunk = f"{current_chunk}\n\n{unit}"
                else:
                    if len(current_chunk) >= target_min or not unit.startswith("|"):
                        raw_chunks.append({
                            "chunk_id": f"{md_path.stem}_c{idx:02d}",
                            "source_file": md_path.name,
                            "heading": current_heading,
                            "text": current_chunk.strip(),
                        })
                        idx += 1
                        tail = current_chunk[-overlap_chars:].strip() if overlap_chars > 0 else ""
                        if tail and not tail.startswith("|") and len(tail) + 2 + len(unit) <= target_max:
                            current_chunk = f"{tail}\n\n{unit}"
                        else:
                            current_chunk = unit
                        current_heading = heading
                    else:
                        current_chunk = f"{current_chunk}\n\n{unit}"

        if current_chunk.strip():
            raw_chunks.append({
                "chunk_id": f"{md_path.stem}_c{idx:02d}",
                "source_file": md_path.name,
                "heading": current_heading,
                "text": current_chunk.strip(),
            })

    merged: List[Dict] = []
    for ch in raw_chunks:
        if (
            merged
            and merged[-1]["source_file"] == ch["source_file"]
            and len(ch["text"]) < 350
            and len(merged[-1]["text"]) + 2 + len(ch["text"]) <= 850
        ):
            merged[-1]["text"] = f"{merged[-1]['text']}\n\n{ch['text']}"
        else:
            merged.append(ch)

    return merged


def build_and_persist_chroma(chunks: List[Dict]) -> None:
    model = SentenceTransformer(EMBED_MODEL)
    texts = [c["text"] for c in chunks]
    embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()

    client = chromadb.PersistentClient(path=str(PERSIST_DIR))
    existing = [col.name for col in client.list_collections()]
    if COLLECTION_NAME in existing:
        client.delete_collection(COLLECTION_NAME)

    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )
    collection.add(
        ids=[c["chunk_id"] for c in chunks],
        documents=texts,
        embeddings=embeddings,
        metadatas=[{"source_file": c["source_file"], "heading": c["heading"]} for c in chunks],
    )
    print(f"Persisted {len(chunks)} chunks into ChromaDB at '{PERSIST_DIR}' (collection='{COLLECTION_NAME}').")


def main() -> None:
    chunks = chunk_policy_documents(target_min=500, target_max=800, overlap_chars=100)
    lengths = [len(c["text"]) for c in chunks]
    print(f"Total chunks: {len(chunks)}")
    print(f"Min chars: {min(lengths)} | Max chars: {max(lengths)} | Avg chars: {sum(lengths)/len(lengths):.1f}")
    build_and_persist_chroma(chunks)


if __name__ == "__main__":
    main()