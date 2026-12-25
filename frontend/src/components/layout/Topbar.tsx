import { ChevronDown, Menu, Sparkles } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import {
  DECISION_MODELS,
  type DecisionModelId,
  type GeminiModel,
} from "../../lib/api";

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
  const [isModelMenuOpen, setIsModelMenuOpen] = useState(false);
  const [activeModelIndex, setActiveModelIndex] = useState(0);
  const modelSelectRef = useRef<HTMLDivElement>(null);
  const modelMenuRef = useRef<HTMLDivElement>(null);
  const modelTriggerRef = useRef<HTMLButtonElement>(null);
  const selectedModelIndex = models.findIndex(
    (model) => model.id === selectedModel,
  );
  const currentModel = models[selectedModelIndex];

  useEffect(() => {
    if (disabled || models.length === 0) setIsModelMenuOpen(false);
  }, [disabled, models.length]);

  useEffect(() => {
    if (!isModelMenuOpen) return;
    modelMenuRef.current?.focus();

    function closeOnOutsideClick(event: PointerEvent) {
      if (
        event.target instanceof Node &&
        !modelSelectRef.current?.contains(event.target)
      ) {
        setIsModelMenuOpen(false);
      }
    }

    document.addEventListener("pointerdown", closeOnOutsideClick);
    return () =>
      document.removeEventListener("pointerdown", closeOnOutsideClick);
  }, [isModelMenuOpen, selectedModelIndex]);

  function openModelMenu(index = selectedModelIndex) {
    if (disabled || models.length === 0) return;
    setActiveModelIndex(index >= 0 ? index : 0);
    setIsModelMenuOpen(true);
  }

  function chooseModel(modelId: string) {
    onSelectModel(modelId);
    setIsModelMenuOpen(false);
    modelTriggerRef.current?.focus();
  }

  function handleTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      openModelMenu(
        selectedModelIndex < 0
          ? 0
          : (selectedModelIndex +
              (event.key === "ArrowDown" ? 1 : models.length - 1)) %
              models.length,
      );
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (isModelMenuOpen) setIsModelMenuOpen(false);
      else openModelMenu();
    }
  }

  function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setActiveModelIndex((index) =>
        (index + (event.key === "ArrowDown" ? 1 : models.length - 1)) %
        models.length,
      );
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      setActiveModelIndex(event.key === "Home" ? 0 : models.length - 1);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      const activeModel = models[activeModelIndex];
      if (activeModel) chooseModel(activeModel.id);
    } else if (event.key === "Escape") {
      event.preventDefault();
      setIsModelMenuOpen(false);
      modelTriggerRef.current?.focus();
    } else if (event.key === "Tab") {
      setIsModelMenuOpen(false);
    }
  }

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
        <div
          className={`model-select-wrap ${isModelMenuOpen ? "is-open" : ""}`}
          ref={modelSelectRef}
        >
          <span className="model-orb">
            <Sparkles size={13} />
          </span>
          <span className="model-select-content">
            <span className="model-select-label">AI MODEL</span>
            <button
              className="model-select-trigger"
              ref={modelTriggerRef}
              type="button"
              aria-label="Select Gemini model"
              aria-haspopup="listbox"
              aria-expanded={isModelMenuOpen}
              aria-controls="gemini-model-options"
              aria-activedescendant={
                isModelMenuOpen
                  ? `gemini-model-option-${activeModelIndex}`
                  : undefined
              }
              disabled={models.length === 0 || disabled}
              onClick={() =>
                isModelMenuOpen
                  ? setIsModelMenuOpen(false)
                  : openModelMenu()
              }
              onKeyDown={handleTriggerKeyDown}
            >
              <span>{currentModel?.display_name ?? "Choose model"}</span>
              <ChevronDown
                className="model-select-chevron"
                size={14}
                aria-hidden="true"
              />
            </button>
          </span>
          <div
            className="model-select-menu"
            id="gemini-model-options"
            role="listbox"
            aria-label="Gemini models"
            aria-hidden={!isModelMenuOpen}
            aria-activedescendant={
              isModelMenuOpen
                ? `gemini-model-option-${activeModelIndex}`
                : undefined
            }
            tabIndex={-1}
            ref={modelMenuRef}
            onKeyDown={handleMenuKeyDown}
          >
            {models.map((model, index) => (
              <div
                className={`model-select-option ${model.id === selectedModel ? "selected" : ""} ${index === activeModelIndex && isModelMenuOpen ? "active" : ""}`}
                id={`gemini-model-option-${index}`}
                key={model.id}
                role="option"
                aria-selected={model.id === selectedModel}
                onClick={() => chooseModel(model.id)}
                onMouseEnter={() => setActiveModelIndex(index)}
              >
                <span>{model.display_name}</span>
                <small>{model.id}</small>
              </div>
            ))}
          </div>
        </div>
        <label className="decision-model-wrap">
          <span className="model-select-label">DECISION MODEL</span>
          <select
            aria-label="Select Gemini decision model"
            className="decision-model-select"
            value={selectedDecisionModel}
            disabled={disabled}
            onChange={(event) => {
              const model = DECISION_MODELS.find(
                ({ id }) => id === event.target.value,
              );
              if (model) onSelectDecisionModel(model.id);
            }}
          >
            {DECISION_MODELS.map((model) => (
              <option key={model.id} value={model.id}>
                {model.display_name}
              </option>
            ))}
          </select>
        </label>
      </div>
    </header>
  );
}
