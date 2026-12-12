import { Database, HardDrive } from "lucide-react";

type ConnectionStatusProps = {
  apiOnline: boolean | null;
  graphAvailable: boolean | null;
};

export function ConnectionStatus({
  apiOnline,
  graphAvailable,
}: ConnectionStatusProps) {
  return (
    <div className="sidebar-bottom">
      <div className="connection-card">
        <div className="connection-icon">
          <Database size={16} />
        </div>
        <div className="connection-copy">
          <strong>Knowledge graph</strong>
          <span>
            {apiOnline === null
              ? "Checking connection"
              : !apiOnline
                ? "Backend unavailable"
                : graphAvailable
                  ? "Neo4j available"
                  : "Neo4j unavailable · responses paused"}
          </span>
        </div>
        <span
          className={`status-dot ${apiOnline && graphAvailable ? "online" : apiOnline === false || graphAvailable === false ? "offline" : ""}`}
        />
      </div>
      <div className="local-note">
        <HardDrive size={15} />
        <span>Chat history saved locally.</span>
      </div>
    </div>
  );
}
