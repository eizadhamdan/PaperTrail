export const progressLabels: Record<string, string> = {
  query_understanding: "Planning retrieval",
  graph_retrieval: "Searching the knowledge graph",
  semantic_retrieval: "Searching paper abstracts",
  hybrid_retrieval: "Searching both sources",
  candidate_fusion: "Combining candidates",
  graph_expansion: "Expanding paper context",
  reranker: "Ranking evidence",
  evidence_grader: "Checking evidence",
  rewrite_query: "Preparing a focused retry",
  abstain: "Checking evidence sufficiency",
  synthesis: "Drafting grounded claims",
  verify_claims: "Validating claims",
};
