import type { RetrievalTrace } from "../../lib/api";

type AgentAttemptsProps = {
  retrieval: RetrievalTrace;
};

export function AgentAttempts({ retrieval }: AgentAttemptsProps) {
  return (
    <>
      {retrieval.agent_mode && (
        <p className="retrieval-note">Retrieval mode: {retrieval.agent_mode}</p>
      )}
      {retrieval.route_reason && (
        <p className="retrieval-note">Route: {retrieval.route_reason}</p>
      )}
      {retrieval.tool_calls && retrieval.tool_calls.length > 0 && (
        <section className="retrieval-section">
          <h4>Tool calls</h4>
          {retrieval.tool_calls.map((call, index) => (
            <details
              className="retrieval-query"
              key={`tool-${call.step}-${call.tool}-${index}`}
            >
              <summary>
                Step {call.step} · {call.tool} · {call.result_count} results ·{" "}
                {call.duration_ms} ms
              </summary>
              <p className="retrieval-note">
                Arguments: {JSON.stringify(call.arguments)}
              </p>
              {call.error && (
                <p className="retrieval-note">Error: {call.error}</p>
              )}
            </details>
          ))}
        </section>
      )}
      {retrieval.attempts && retrieval.attempts.length > 0 && (
        <section className="retrieval-section">
          <h4>Agent attempts</h4>
          {retrieval.attempts.map((attempt) => (
            <details className="retrieval-query" key={`attempt-${attempt.attempt}`}>
              <summary>
                Attempt {attempt.attempt} · {attempt.route ?? "unknown route"} ·{" "}
                {attempt.grade.sufficient
                  ? "sufficient evidence"
                  : "evidence incomplete"}
              </summary>
              <p className="retrieval-note">Query: {attempt.query}</p>
              {attempt.grade.missing_facets &&
                attempt.grade.missing_facets.length > 0 && (
                  <p className="retrieval-note">
                    Missing: {attempt.grade.missing_facets.join("; ")}
                  </p>
                )}
              {attempt.grade.rewritten_query && (
                <p className="retrieval-note">
                  Retry query: {attempt.grade.rewritten_query}
                </p>
              )}
              {attempt.retrieved_ids.length > 0 && (
                <p className="retrieval-note">
                  Evidence IDs: {attempt.retrieved_ids.join(", ")}
                </p>
              )}
              {attempt.errors.map((error, index) => (
                <p className="retrieval-note" key={`${error.tool}-${index}`}>
                  {error.tool}: {error.error}
                </p>
              ))}
            </details>
          ))}
        </section>
      )}
      {retrieval.claim_verification &&
        retrieval.claim_verification.length > 0 && (
          <section className="retrieval-section">
            <h4>
              Claim verification
              {retrieval.claim_verification_enabled ? "" : " (disabled)"}
            </h4>
            {retrieval.claim_verification.map((verification) => (
              <p
                className="retrieval-note"
                key={`claim-${verification.claim_index}`}
              >
                Claim {verification.claim_index + 1}: {verification.status}
                {verification.explanation
                  ? ` — ${verification.explanation}`
                  : ""}
              </p>
            ))}
          </section>
        )}
    </>
  );
}
