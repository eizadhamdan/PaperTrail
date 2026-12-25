import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from papertrail import chat_store
from papertrail.automation import backends, events, ingest, router, store

KEY = "k" * 24


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_store, "DATABASE_PATH", tmp_path / "t.sqlite3")
    monkeypatch.setenv("PAPERTRAIL_AUTOMATION_KEY", KEY)
    chat_store.initialize_database()
    app = FastAPI()
    app.include_router(router.automation_router)
    app.include_router(router.ui_router)
    return TestClient(app)


H = {"X-API-Key": KEY}


def paper(i, **kw):
    return {"id": f"W{i}", "title": f"T{i}", "summary": f"abstract {i}", **kw}


def fake_deps(existing=()):
    calls = {"graph": [], "vec": []}
    deps = ingest.IngestDeps(
        existing_ids=lambda ids: {i for i in ids if i in existing},
        embed=lambda texts: [[0.0] for _ in texts],
        upsert_graph=lambda rows: calls["graph"].append(rows),
        upsert_vectors=lambda recs, emb: calls["vec"].append(recs),
        extract_concepts=lambda t, s: ["Transformer"],
    )
    return deps, calls


def test_auth_fails_closed_and_rejects_bad_key(client, monkeypatch):
    assert client.get("/api/automation/ping").status_code == 401
    assert client.get("/api/automation/ping", headers={"X-API-Key": "x"}).status_code == 401
    assert client.get("/api/automation/ping", headers=H).status_code == 200
    monkeypatch.delenv("PAPERTRAIL_AUTOMATION_KEY")
    assert client.get("/api/automation/ping", headers=H).status_code == 503


def test_ingest_dedupes_skips_existing_and_limits_llm():
    deps, calls = fake_deps(existing={"W1"})
    papers = [ingest.PaperIn(**paper(i)) for i in (1, 2, 2, 3, 4)]
    result = ingest.ingest_papers(papers, deps=deps, max_llm=2)
    assert result.received == 5
    assert result.duplicates_in_request == 1
    assert result.skipped_existing == 1
    assert result.ingested == 3
    assert result.concepts_extracted == 2
    assert [r["paper_id"] for r in calls["graph"][0]] == ["W2", "W3", "W4"]
    assert "Transformer" in calls["graph"][0][0]["concepts"]
    assert "Transformer" not in calls["graph"][0][2]["concepts"]


def test_ingest_survives_concept_failure():
    deps, _ = fake_deps()
    deps.extract_concepts = lambda t, s: (_ for _ in ()).throw(RuntimeError("429"))
    result = ingest.ingest_papers([ingest.PaperIn(**paper(1))], deps=deps, max_llm=5)
    assert result.ingested == 1 and result.concept_failures == 1


def test_ingest_busy_lock():
    assert ingest.INGEST_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(ingest.IngestBusyError):
            ingest.ingest_papers([ingest.PaperIn(**paper(1))], deps=fake_deps()[0])
    finally:
        ingest.INGEST_LOCK.release()


def test_ingest_endpoint_validates(client):
    assert client.post("/api/automation/ingest", json={"papers": []}, headers=H).status_code == 422
    bad = client.post("/api/automation/ingest", json={"papers": [paper("bad id!")]}, headers=H)
    assert bad.status_code == 422


def test_watchlist_crud_and_duplicates(client):
    created = client.post("/api/watchlist", json={"query": "graph neural networks"})
    assert created.status_code == 201
    assert client.post("/api/watchlist", json={"query": "Graph Neural Networks"}).status_code == 409
    assert len(client.get("/api/watchlist").json()) == 1
    assert client.delete(f"/api/watchlist/{created.json()['id']}").status_code == 204
    assert client.delete("/api/watchlist/nope").status_code == 404


def test_digest_returns_only_unseen_then_ack(client, monkeypatch):
    topic = client.post("/api/watchlist", json={"query": "retrieval augmented"}).json()
    hits = [
        {"paper_id": f"W{i}", "document": "abs", "metadata": {"title": f"T{i}"}}
        for i in (1, 2)
    ]
    monkeypatch.setattr(backends, "search_vectors", lambda q, n_results, since_epoch=None: hits)
    body = client.get("/api/automation/digest", headers=H).json()
    assert body["total_new_papers"] == 2
    assert body["topics"][0]["new_papers"][0]["url"] == "https://openalex.org/W1"
    ack = client.post(
        "/api/automation/digest/ack",
        json={"topic_id": topic["id"], "paper_ids": ["W1", "W2"]},
        headers=H,
    )
    assert ack.status_code == 204
    assert client.get("/api/automation/digest", headers=H).json()["total_new_papers"] == 0


def test_feedback_emits_event_on_downvote(client, monkeypatch):
    sent = []
    monkeypatch.setattr(router, "emit_event", lambda name, data, **kw: sent.append((name, data)))
    conv = chat_store.create_conversation()
    chat_store.add_user_message(conv["id"], "what is RAG?")
    msg = chat_store.add_assistant_message(conv["id"], "an answer")
    body = {"conversation_id": conv["id"], "message_id": msg["id"], "rating": "down"}
    assert client.post("/api/feedback", json=body).status_code == 201
    assert sent[0][0] == "feedback.negative" and sent[0][1]["question"] == "what is RAG?"
    assert client.post("/api/feedback", json={**body, "message_id": 9999}).status_code == 404


def test_emit_event_is_noop_without_url_and_never_raises(monkeypatch):
    monkeypatch.delenv("N8N_WEBHOOK_URL", raising=False)
    events.emit_event("x", {}, wait=True)
    monkeypatch.setenv("N8N_WEBHOOK_URL", "http://127.0.0.1:9/none")
    events.emit_event("x", {"a": "b" * 2000}, wait=True)  # connection refused is swallowed
