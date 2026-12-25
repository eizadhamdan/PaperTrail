"""n8n automation layer for PaperTrail.

Everything n8n needs lives here: an API-key protected `/api/automation/*`
surface (ingest, digest, ask, watchlist), UI-facing watchlist and feedback
endpoints, and a fire-and-forget outbound webhook emitter.

Heavy dependencies (ChromaDB, Neo4j, sentence-transformers, Gemini) are only
imported inside `backends.py` functions, so importing this package stays cheap.
"""
