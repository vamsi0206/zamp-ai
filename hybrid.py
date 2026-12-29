# pip install google-genai tavily-python rank-bm25 numpy
# Set two environment variables first: GEMINI_API_KEY and TAVILY_API_KEY
import os
import re

from dotenv import load_dotenv
load_dotenv()

import numpy as np
from google import genai
from rank_bm25 import BM25Okapi
from tavily import TavilyClient


def words(text):
    return re.findall(r"\w+", text.lower())


def search(queries):
    """Tavily search. Each result snippet is one chunk; duplicate URLs are dropped."""
    tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    found = {}
    for q in queries:
        for r in tavily.search(q, max_results=5, time_range="year",
                               exclude_domains=["indeed.com"])["results"]:
            found[r["url"]] = {"url": r["url"], "text": f"{r['title']}. {r['content']}"}
    return list(found.values())


def hybrid_rank(question, chunks, top_n=8):
    if not chunks:
        return []
    texts = [c["text"] for c in chunks]

    # 1. BM25: matching words
    bm25 = BM25Okapi([words(t) for t in texts]).get_scores(words(question))

    # 2. Embeddings: matching meaning
    client = genai.Client()
    result = client.models.embed_content(
        model="gemini-embedding-001", contents=[question] + texts
    )
    vectors = np.array([e.values for e in result.embeddings])
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    semantic = vectors[1:] @ vectors[0]

    # 3. Reciprocal rank fusion: add 1 / (60 + position) from both lists
    scores = np.zeros(len(chunks))
    for method in (bm25, semantic):
        for position, i in enumerate(np.argsort(-np.asarray(method)), start=1):
            scores[i] += 1 / (60 + position)

    return [chunks[i] for i in np.argsort(-scores)[:top_n]]


if __name__ == "__main__":
    name, company = "amit jain", "Zamp Ai"
    offering = "invoice automation for finance teams"

    chunks = search([
        f"{name} {company} recent interview",
        f"{company} finance operations news",
        f"{company} hiring accounts payable",
    ])
    question = f"{company} {name}: signs they need {offering}"

    for c in hybrid_rank(question, chunks):
        print(c["url"])
        print(c["text"][:200], "\n")