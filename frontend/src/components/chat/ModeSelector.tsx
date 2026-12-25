import type { WorkflowMode } from "../../lib/api";

type ModeSelectorProps = {
  value: WorkflowMode;
  disabled: boolean;
  onChange: (mode: WorkflowMode) => void;
};

const modes: { value: WorkflowMode; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "general", label: "General" },
  { value: "research", label: "Research" },
  { value: "documents", label: "Documents" },
  { value: "data", label: "Data" },
  { value: "web", label: "Web" },
];

export function ModeSelector({
  value,
  disabled,
  onChange,
}: ModeSelectorProps) {
  return (
    <label className="mode-selector">
      <span>Mode</span>
      <select
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value as WorkflowMode)}
      >
        {modes.map((mode) => (
          <option key={mode.value} value={mode.value}>
            {mode.label}
          </option>
        ))}
      </select>
    </label>
  );
}
