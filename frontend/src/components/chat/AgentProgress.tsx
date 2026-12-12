import { Check, LoaderCircle } from "lucide-react";
import type { AgentProgressEvent } from "../../lib/api";
import { progressLabels } from "../../lib/progress";

type AgentProgressProps = {
  progress: AgentProgressEvent[];
  onStop: () => void;
};

export function AgentProgress({ progress, onStop }: AgentProgressProps) {
  const starts = progress.filter((event) => event.type === "node_start");
  const steps = starts.map((start) => ({
    start,
    end: progress.find(
      (event) =>
        event.type === "node_end" &&
        event.node === start.node &&
        event.attempt === start.attempt,
    ),
  }));
  const retry = [...progress]
    .reverse()
    .find(
      (event) =>
        event.type === "node_end" &&
        event.node === "evidence_grader" &&
        event.detail?.sufficient === false &&
        event.detail?.rewritten_query,
    );
  const isRunning = steps.some(({ end }) => !end);

  return (
    <div className="message-content-wrap agent-progress" role="status">
      <div className="message-label">
        PAPERTRAIL <span className="thinking-label">WORKING</span>
      </div>
      {retry?.detail?.rewritten_query && (
        <p className="agent-progress-retry">
          Retrying: {retry.detail.rewritten_query}
        </p>
      )}
      <ol className="agent-progress-list">
        {steps.map(({ start, end }, index) => (
          <li
            className="agent-progress-step"
            key={`${start.attempt}-${start.node}-${index}`}
          >
            {end ? (
              <Check
                className="agent-progress-icon agent-progress-complete"
                size={16}
                aria-hidden="true"
              />
            ) : (
              <LoaderCircle
                className="agent-progress-icon agent-progress-running"
                size={16}
                aria-hidden="true"
              />
            )}
            <span>
              {progressLabels[start.node] ?? start.node}
              {start.attempt > 1 ? ` (attempt ${start.attempt})` : ""}
              {end && end.duration_ms !== undefined
                ? ` · ${end.duration_ms} ms`
                : ""}
            </span>
          </li>
        ))}
        {!isRunning && steps.length > 0 && (
          <li className="agent-progress-step">
            <LoaderCircle
              className="agent-progress-icon agent-progress-running"
              size={16}
              aria-hidden="true"
            />
            <span>Finalizing grounded answer</span>
          </li>
        )}
        {steps.length === 0 && (
          <li className="agent-progress-step">
            <LoaderCircle
              className="agent-progress-icon agent-progress-running"
              size={16}
              aria-hidden="true"
            />
            <span>Starting research</span>
          </li>
        )}
      </ol>
      <button
        className="agent-progress-stop"
        type="button"
        onClick={onStop}
        title="Stop waiting for this response. The agent may continue on the server."
      >
        Stop
      </button>
    </div>
  );
}
