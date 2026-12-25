import { useEffect, useRef, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp, Square } from "lucide-react";
import type { WorkflowMode } from "../../lib/api";
import { ModeSelector } from "./ModeSelector";

type ComposerProps = {
  value: string;
  disabled: boolean;
  isSending: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStopGenerating: () => void;
  onTextareaReady: (textarea: HTMLTextAreaElement | null) => void;
  mode: WorkflowMode;
  onModeChange: (mode: WorkflowMode) => void;
};

export function Composer({
  value,
  disabled,
  isSending,
  onChange,
  onSubmit,
  onStopGenerating,
  onTextareaReady,
  mode,
  onModeChange,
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
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form
      className="rounded-[10px] border-2 border-[#64748b] bg-[#fffefa] px-[18px] pt-[14px] pb-[10px] shadow-[0_4px_18px_rgba(43,57,46,0.07)] transition-[border-color,box-shadow] duration-200 focus-within:border-[#557760] focus-within:shadow-[0_0_0_3px_rgba(40,96,77,0.12),0_5px_20px_rgba(43,78,56,0.11)]"
      onSubmit={submit}
    >
      <textarea
        ref={textareaRef}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={handleKeyDown}
        className="block max-h-40 min-h-8 w-full resize-none border-0 bg-transparent text-[15px]! leading-[1.7] text-[#29382e] outline-none placeholder:text-[#68766b] focus-visible:outline-none!"
        placeholder="Ask PaperTrail anything about your research..."
        rows={1}
        aria-label="Message PaperTrail"
        maxLength={4000}
        disabled={disabled}
      />
      <div className="mt-[7px] flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <ModeSelector
            value={mode}
            disabled={disabled}
            onChange={onModeChange}
          />
          <div className="flex items-center gap-[5px] text-[13px] text-[#647166]">
            <span className="text-[#3f5145]">↵</span> to send{" "}
            <span className="mx-0.5 text-[#a3ada2]">·</span>{" "}
            <span className="text-[#3f5145]">⇧ ↵</span> new line
          </div>
        </div>
        <div className="flex items-center gap-2.5">
          <span className="text-[13px] text-[#68766b]">
            {value.length > 0 ? `${value.length}/4000` : ""}
          </span>
          {isSending ? (
            <button
              className="grid h-8 w-8 place-items-center rounded-lg border-0 bg-[#9f4638] text-white! transition-colors hover:bg-[#853a30] hover:-translate-y-px"
              type="button"
              onClick={onStopGenerating}
              aria-label="Stop generating"
              title="Stop receiving updates; the query may continue on the server"
            >
              <Square size={14} fill="currentColor" />
            </button>
          ) : (
            <button
              className="grid h-8 w-8 place-items-center rounded-lg border-0 bg-[#065f46] text-white! transition-colors enabled:hover:bg-[#064e3b] enabled:hover:-translate-y-px disabled:cursor-not-allowed disabled:bg-[#d9dfd7] disabled:text-[#9ea79d]!"
              type="submit"
              disabled={!value.trim() || disabled}
              aria-label="Send message"
            >
              <ArrowUp size={18} />
            </button>
          )}
        </div>
      </div>
    </form>
  );
}
