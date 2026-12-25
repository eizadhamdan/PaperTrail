import { Menu } from "lucide-react";
import {
  DECISION_MODELS,
  type DecisionModelId,
  type GeminiModel,
} from "../../lib/api";
import { ModelSelect } from "./ModelSelect";

type TopbarProps = {
  title: string;
  models: GeminiModel[];
  selectedModel: string;
  selectedDecisionModel: DecisionModelId;
  disabled: boolean;
  onSelectModel: (modelId: string) => void;
  onSelectDecisionModel: (modelId: DecisionModelId) => void;
  onOpenNavigation: () => void;
};

export function Topbar({
  title,
  models,
  selectedModel,
  selectedDecisionModel,
  disabled,
  onSelectModel,
  onSelectDecisionModel,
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
        <ModelSelect
          label="SELECT LLM"
          ariaLabel="Select LLM"
          options={models}
          selectedModel={selectedModel}
          disabled={disabled}
          idPrefix="llm-model"
          onSelectModel={onSelectModel}
        />
        <ModelSelect
          label="DECISION MODEL"
          ariaLabel="Select Gemini decision model"
          options={DECISION_MODELS}
          selectedModel={selectedDecisionModel}
          disabled={disabled}
          idPrefix="decision-model"
          onSelectModel={onSelectDecisionModel}
        />
      </div>
    </header>
  );
}
