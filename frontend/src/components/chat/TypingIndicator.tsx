type TypingIndicatorProps = {
  label?: string;
};

export function TypingIndicator({
  label = "SEARCHING YOUR LIBRARY",
}: TypingIndicatorProps) {
  return (
    <div className="message-content-wrap">
      <div className="message-label">
        PAPERTRAIL <span className="thinking-label">{label}</span>
      </div>
      <div className="typing-indicator" aria-label={label.toLowerCase()}>
        <i />
        <i />
        <i />
      </div>
    </div>
  );
}
