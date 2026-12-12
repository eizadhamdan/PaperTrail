import { ChevronDown, Menu, Sparkles } from "lucide-react";
import type { GeminiModel } from "../../lib/api";

type TopbarProps = {
  title: string;
  models: GeminiModel[];
  selectedModel: string;
  disabled: boolean;
  onSelectModel: (modelId: string) => void;
  onOpenNavigation: () => void;
};

export function Topbar({
  title,
  models,
  selectedModel,
  disabled,
  onSelectModel,
  onOpenNavigation,
}: TopbarProps) {
  return (
    <header className="topbar">
      <div className="topbar-leading">
        <button
          className="icon-button mobile-menu"
          onClick={onOpenNavigation}
          aria-label="Open navigation"
          type="button"
        >
          <Menu size={18} />
        </button>
        <div className="breadcrumb">
          <span>Workspace</span>
          <span className="breadcrumb-separator">/</span>
          <strong>{title}</strong>
        </div>
      </div>
      <div className="topbar-trailing">
        <label className="model-select-wrap">
          <span className="model-orb">
            <Sparkles size={13} />
          </span>
          <span className="model-select-content">
            <span className="model-select-label">Select model</span>
            <span className="model-select-control">
              <select
                aria-label="Select Gemini model"
                value={selectedModel}
                disabled={models.length === 0 || disabled}
                onChange={(event) => onSelectModel(event.target.value)}
              >
                {models.length === 0 && (
                  <option value="" disabled>
                    Select model
                  </option>
                )}
                {models.map((model) => (
                  <option key={model.id} value={model.id}>
                    {model.display_name}
                  </option>
                ))}
              </select>
              <ChevronDown size={14} aria-hidden="true" />
            </span>
          </span>
        </label>
      </div>
    </header>
  );
}
