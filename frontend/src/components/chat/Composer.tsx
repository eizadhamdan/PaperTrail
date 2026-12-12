import { useEffect, useRef, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp } from "lucide-react";

type ComposerProps = {
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onTextareaReady: (textarea: HTMLTextAreaElement | null) => void;
};

export function Composer({
  value,
  disabled,
  onChange,
  onSubmit,
  onTextareaReady,
}: ComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const textarea = textareaRef.current;
    onTextareaReady(textarea);
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 160)}px`;
  }, [value, onTextareaReady]);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!disabled && value.trim()) onSubmit();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form className="composer" onSubmit={submit}>
      <textarea
        ref={textareaRef}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask PaperTrail anything about your research..."
        rows={1}
        aria-label="Message PaperTrail"
        maxLength={4000}
        disabled={disabled}
      />
      <div className="composer-controls">
        <div className="composer-hint">
          <span className="keycap">↵</span> to send{" "}
          <span className="hint-separator">·</span>{" "}
          <span className="keycap">⇧ ↵</span> new line
        </div>
        <div className="composer-actions">
          <span className="character-count">
            {value.length > 0 ? `${value.length}/4000` : ""}
          </span>
          <button
            className="send-button"
            type="submit"
            disabled={!value.trim() || disabled}
            aria-label="Send message"
          >
            <ArrowUp size={18} />
          </button>
        </div>
      </div>
    </form>
  );
}
