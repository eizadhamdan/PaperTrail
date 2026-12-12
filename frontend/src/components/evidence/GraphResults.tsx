import type { RetrievalTrace } from "../../lib/api";

type GraphResultsProps = {
  retrieval: RetrievalTrace;
};

export function GraphResults({ retrieval }: GraphResultsProps) {
  return (
    <section className="retrieval-section">
      <h4>Knowledge graph</h4>
      {retrieval.graph_queries.map((attempt, index) => (
        <details
          className="retrieval-query"
          key={`${attempt.kind}-${index}`}
        >
          <summary>
            {attempt.tool ?? attempt.kind} · {attempt.result_count} rows
          </summary>
          {attempt.cypher && (
            <pre>
              <code>{attempt.cypher}</code>
            </pre>
          )}
          {attempt.error && (
            <p className="retrieval-note">{attempt.error}</p>
          )}
          {attempt.parameters?.terms !== undefined && (
            <p className="retrieval-note">
              Search terms: {String(attempt.parameters.terms)}
            </p>
          )}
        </details>
      ))}
      {retrieval.graph_results_truncated && (
        <p className="retrieval-note">
          Showing the first 20 of {retrieval.graph_result_count} graph rows.
        </p>
      )}
      {retrieval.graph_records.length === 0 ? (
        <p className="retrieval-note">
          {retrieval.route === "semantic"
            ? "Graph retrieval was not selected for this question."
            : retrieval.errors?.some(
                  (error) =>
                    error.tool === "graph" || error.tool === "graph_expansion",
                )
              ? "Graph retrieval was unavailable for this request."
              : "The graph retrieval ran but returned no matching rows."}
        </p>
      ) : (
        <div className="graph-records">
          {retrieval.graph_records.map((record, index) => (
            <details className="graph-record" key={index}>
              <summary>Graph row {index + 1}</summary>
              <pre>
                <code>{JSON.stringify(record, null, 2)}</code>
              </pre>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}
