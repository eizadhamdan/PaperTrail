import type { RetrievalTrace } from "../../lib/api";
import { AgentAttempts } from "./AgentAttempts";
import { DecisionTrace } from "./DecisionTrace";
import { GraphResults } from "./GraphResults";
import { PaperSources } from "./PaperSources";

type RetrievalEvidenceProps = {
  retrieval: RetrievalTrace;
};

export function RetrievalEvidence({ retrieval }: RetrievalEvidenceProps) {
  const decisionTrace = retrieval.decision_trace;
  const decisionModel =
    typeof decisionTrace?.decision_model === "string"
      ? decisionTrace.decision_model
      : null;
  const decisionStatus =
    decisionTrace?.decision_model_used === true
      ? "used"
      : decisionTrace?.decision_status === "manual_mode"
        ? "not used"
        : "heuristic fallback";

  return (
    <details className="retrieval-evidence">
      <summary>
        <span>Retrieval evidence</span>
        <span className="retrieval-counts">
          {retrieval.route ? `${retrieval.route} · ` : ""}
          Neo4j{" "}
          {retrieval.route === "semantic"
            ? "not queried"
            : `${retrieval.graph_result_count} rows`}
          <span aria-hidden="true"> · </span>
          ChromaDB {retrieval.vector_hit_count} papers
          {decisionModel && (
            <>
              <span aria-hidden="true"> · </span>
              {decisionModel} {decisionStatus}
            </>
          )}
          {retrieval.attempts && retrieval.attempts.length > 1
            ? ` · ${retrieval.attempts.length} attempts`
            : ""}
        </span>
      </summary>
      <div className="retrieval-body">
        <PaperSources sources={retrieval.vector_sources} />
        <DecisionTrace retrieval={retrieval} />
        <details className="technical-details">
          <summary>Technical details</summary>
          <AgentAttempts retrieval={retrieval} />
          <GraphResults retrieval={retrieval} />
        </details>
      </div>
    </details>
  );
}
