import os
from pathlib import Path
from typing import Dict, List
import chromadb
from dotenv import load_dotenv
from groq import Groq
from sentence_transformers import SentenceTransformer


PERSIST_DIR = Path("./chroma_policy_db")
COLLECTION_NAME = "roshni_policies"
EMBED_MODEL = "all-MiniLM-L6-v2"
TOP_K = 4
MIN_SIMILARITY = 0.35
GROQ_MODELS = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]


def load_groq_client() -> Groq:
    for env_path in [Path(".env"), Path("365 Eletric AI Assistent Project (Student)/.env")]:
        if env_path.exists():
            load_dotenv(env_path)
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY not found in .env")
    return Groq(api_key=api_key)


def retrieve_chunks(
    collection,
    model: SentenceTransformer,
    question: str,
    top_k: int = TOP_K,
) -> List[Dict]:
    q_emb = model.encode([question], normalize_embeddings=True, show_progress_bar=False).tolist()
    res = collection.query(
        query_embeddings=q_emb,
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )
    hits: List[Dict] = []
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    dists = res.get("distances", [[]])[0]

    for doc, meta, dist in zip(docs, metas, dists):
        similarity = round(max(0.0, 1.0 - float(dist)), 4)
        hits.append({
            "source_file": meta.get("source_file", "unknown"),
            "heading": meta.get("heading", "unknown"),
            "similarity": similarity,
            "text": doc,
        })
    return hits


def call_groq_with_fallback(client: Groq, prompt: str) -> str:
    last_err = None
    for model_name in GROQ_MODELS:
        try:
            resp = client.chat.completions.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
            )
            content = (resp.choices[0].message.content or "").strip()
            if content:
                return content
        except Exception as err:
            last_err = err
    if last_err is not None:
        raise last_err
    return "insufficient evidence"


def answer_from_context(
    client: Groq,
    question: str,
    hits: List[Dict],
    threshold: float = MIN_SIMILARITY,
) -> Dict:
    relevant_hits = [h for h in hits if h["similarity"] >= threshold]
    if not relevant_hits:
        return {
            "status": "insufficient_evidence",
            "answer": "insufficient evidence",
            "sources": [],
            "relevant_hits": [],
        }

    context_blocks = []
    for i, h in enumerate(relevant_hits, start=1):
        context_blocks.append(
            f"[Passage {i} | Source: {h['source_file']} | Heading: {h['heading']} | Similarity: {h['similarity']}]\n{h['text']}"
        )
    context_str = "\n\n---\n\n".join(context_blocks)

    prompt = (
        "You are an electricity utility policy assistant. Answer ONLY using the provided policy passages.\n"
        "Do NOT invent rules, rates, penalties, or procedures not clearly present in the passages.\n"
        "If the passages do not clearly contain enough evidence to answer, respond ONLY with the exact words: insufficient evidence\n"
        "If you can answer from the passages, give a clear, concise response and end with a 'Sources:' line listing exact filenames used.\n\n"
        f"Policy Passages:\n{context_str}\n\n"
        f"Question: {question}"
    )

    answer_text = call_groq_with_fallback(client, prompt)
    sources = sorted({h["source_file"] for h in relevant_hits})
    is_insufficient = "insufficient evidence" in answer_text.lower()

    if is_insufficient:
        answer_text = "insufficient evidence"

    return {
        "status": "insufficient_evidence" if is_insufficient else "grounded",
        "answer": answer_text,
        "sources": [] if is_insufficient else sources,
        "relevant_hits": relevant_hits,
    }


def main() -> None:
    model = SentenceTransformer(EMBED_MODEL)
    client_db = chromadb.PersistentClient(path=str(PERSIST_DIR))
    collection = client_db.get_collection(name=COLLECTION_NAME)
    groq_client = load_groq_client()

    questions = [
        "What are the protected residential tariff slabs and rates per unit?",
        "How does commercial tariff billing work or what rates apply to commercial users?",
        "What happens if a customer pays their electricity bill after the due date?",
        "How can a customer report a billing dispute or overbilling complaint?",
        "What is the procedure for a new electricity connection or load extension?",
        "How are meter reading issues or faulty/stopped meters handled?",
        "What safety precautions should be taken during heavy rain, flooding, or electrical hazards?",
        "Are there any payment installment or hardship options for unpaid bills?",
        "How are customer complaints routed across departments and escalated if unresolved?",
        "Does the policy cover net metering or solar export buyback rates?",
        "How do you make chicken biryani and what is today's ICC cricket match score?",
    ]

    report_lines = [
        "# Week 2 Policy Retrieval & RAG Evaluation Log",
        f"- Embedding Model: `{EMBED_MODEL}`",
        f"- Vector Store: ChromaDB Persistent (`{PERSIST_DIR}`, collection=`{COLLECTION_NAME}`)",
        f"- Top-K: `{TOP_K}` | Cosine Similarity Threshold: `{MIN_SIMILARITY}`",
        "",
    ]

    for idx, q in enumerate(questions, start=1):
        hits = retrieve_chunks(collection, model, q, top_k=TOP_K)
        top_sim = hits[0]["similarity"] if hits else 0.0
        result = answer_from_context(groq_client, q, hits, threshold=MIN_SIMILARITY)

        print(f"\n=== Q{idx}: {q} ===")
        print("Top retrieved:", [(h["source_file"], h["heading"], h["similarity"]) for h in hits])
        print(f"Status: {result['status']} (max_sim={top_sim}) | Sources: {result['sources']}")
        print(f"Answer:\n{result['answer']}")

        report_lines.extend([
            f"## Q{idx}: {q}",
            f"- **Max Cosine Similarity:** `{top_sim}` | **Status:** `{result['status']}` | **Sources:** `{result['sources']}`",
            f"- **Retrieved Top-{TOP_K}:** `[(h['source_file'], h['heading'], h['similarity']) for h in hits]`".replace(
                "[(h['source_file'], h['heading'], h['similarity']) for h in hits]",
                str([(h["source_file"], h["heading"], h["similarity"]) for h in hits]),
            ),
            "",
            result["answer"],
            "",
            "---",
            "",
        ])

    Path("week2_rag_evaluation.md").write_text("\n".join(report_lines), encoding="utf-8")
    print("\nSaved clean evaluation log to 'week2_rag_evaluation.md'.")


if __name__ == "__main__":
    main()