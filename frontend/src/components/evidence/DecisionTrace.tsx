import type { RetrievalTrace } from "../../lib/api";

type DecisionTraceProps = {
  retrieval: RetrievalTrace;
};

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function probability(value: unknown): number | null {
  const raw =
    typeof value === "number"
      ? value
      : asRecord(value)?.probability;
  return typeof raw === "number" && Number.isFinite(raw)
    ? Math.max(0, Math.min(1, raw))
    : null;
}

function formatLabel(value: string): string {
  return value.replaceAll("_", " ");
}

function ProbabilityBar({
  label,
  value,
  binary = false,
}: {
  label: string;
  value: number;
  binary?: boolean;
}) {
  const percent = Math.round(value * 100);
  return (
    <div className="decision-probability">
      <div className="decision-probability-label">
        <span>{formatLabel(label)}</span>
        <span>
          {binary ? `${percent}% yes · ${100 - percent}% no` : `${percent}%`}
        </span>
      </div>
      <div
        className="decision-probability-track"
        role="meter"
        aria-label={`${formatLabel(label)} probability`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
      >
        <span style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

const statusLabels: Record<string, string> = {
  used: "Model used",
  disabled: "Decision model disabled; heuristic routing used",
  routing_disabled: "Decision routing disabled; heuristic routing used",
  no_api_key: "Decision API key unavailable; heuristic routing used",
  fallback: "Model unavailable; heuristic routing used",
  manual_mode: "Not used (manual workflow selected)",
};

export function DecisionTrace({ retrieval }: DecisionTraceProps) {
  const trace = retrieval.decision_trace;
  if (!trace) return null;

  const probabilities = asRecord(trace.decision_probabilities) ?? {};
  const taskProbabilities = asRecord(probabilities.task_type);
  const taskEntries = Object.entries(taskProbabilities ?? {})
    .map(([label, raw]) => ({ label, value: probability(raw) }))
    .filter(
      (entry): entry is { label: string; value: number } =>
        entry.value !== null,
    )
    .sort((left, right) => right.value - left.value);
  const binaryEntries = [
    ["Current web", probabilities.web],
    ["Workspace sources", probabilities.workspace],
    ["Calculation", probabilities.calculation],
  ].flatMap(([label, raw]) => {
    const value = probability(raw);
    return value === null ? [] : [{ label: String(label), value }];
  });
  const used = trace.decision_model_used === true;
  const model =
    typeof trace.decision_model === "string"
      ? trace.decision_model
      : "Configured default";
  const status =
    typeof trace.decision_status === "string"
      ? statusLabels[trace.decision_status] ?? trace.decision_status
      : used
        ? "Model used"
        : "Decision model not used";

  return (
    <section className="decision-trace" aria-label="Decision model output">
      <div className="decision-trace-heading">
        <h4>Decision model</h4>
        <span className={used ? "decision-status is-used" : "decision-status"}>
          {status}
        </span>
      </div>
      <p className="retrieval-note">{model}</p>
      {taskEntries.length > 0 && (
        <div className="decision-probability-group">
          <h5>Task type probabilities</h5>
          {taskEntries.map(({ label, value }) => (
            <ProbabilityBar key={label} label={label} value={value} />
          ))}
        </div>
      )}
      {binaryEntries.length > 0 && (
        <div className="decision-probability-group">
          <h5>Routing probabilities</h5>
          {binaryEntries.map(({ label, value }) => (
            <ProbabilityBar
              key={label}
              label={label}
              value={value}
              binary
            />
          ))}
        </div>
      )}
      {!taskEntries.length && !binaryEntries.length && (
        <p className="retrieval-note">No probability scores were returned.</p>
      )}
    </section>
  );
}
