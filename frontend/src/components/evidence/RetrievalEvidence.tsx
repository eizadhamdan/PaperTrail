import type { RetrievalTrace } from "../../lib/api";
import { AgentAttempts } from "./AgentAttempts";
import { GraphResults } from "./GraphResults";
import { PaperSources } from "./PaperSources";

type RetrievalEvidenceProps = {
  retrieval: RetrievalTrace;
};

export function RetrievalEvidence({ retrieval }: RetrievalEvidenceProps) {
  return (
    <details className="retrieval-evidence">
      <summary>
        <span>Retrieval evidence</span>
        <span className="retrieval-counts">
          {retrieval.route ? `${retrieval.route} · ` : ""}
          Neo4j {retrieval.graph_result_count} rows
          <span aria-hidden="true"> · </span>
          ChromaDB {retrieval.vector_hit_count} papers
          {retrieval.attempts && retrieval.attempts.length > 1
            ? ` · ${retrieval.attempts.length} attempts`
            : ""}
        </span>
      </summary>
      <div className="retrieval-body">
        <PaperSources sources={retrieval.vector_sources} />
        <details className="technical-details">
          <summary>Technical details</summary>
          <AgentAttempts retrieval={retrieval} />
          <GraphResults retrieval={retrieval} />
        </details>
      </div>
    </details>
  );
}
