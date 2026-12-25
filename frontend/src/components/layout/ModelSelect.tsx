import { ChevronDown, Sparkles } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

type ModelOption<T extends string> = {
  id: T;
  display_name: string;
};

type ModelSelectProps<T extends string> = {
  label: string;
  ariaLabel: string;
  options: readonly ModelOption<T>[];
  selectedModel: T;
  disabled: boolean;
  idPrefix: string;
  onSelectModel: (modelId: T) => void;
};

export function ModelSelect<T extends string>({
  label,
  ariaLabel,
  options,
  selectedModel,
  disabled,
  idPrefix,
  onSelectModel,
}: ModelSelectProps<T>) {
  const [isOpen, setIsOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const selectRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const selectedIndex = options.findIndex((model) => model.id === selectedModel);
  const currentModel = options[selectedIndex];
  const optionsId = `${idPrefix}-options`;

  useEffect(() => {
    if (disabled || options.length === 0) setIsOpen(false);
  }, [disabled, options.length]);

  useEffect(() => {
    if (!isOpen) return;
    menuRef.current?.focus();

    function closeOnOutsideClick(event: PointerEvent) {
      if (
        event.target instanceof Node &&
        !selectRef.current?.contains(event.target)
      ) {
        setIsOpen(false);
      }
    }

    document.addEventListener("pointerdown", closeOnOutsideClick);
    return () => document.removeEventListener("pointerdown", closeOnOutsideClick);
  }, [isOpen, selectedIndex]);

  function openMenu(index = selectedIndex) {
    if (disabled || options.length === 0) return;
    setActiveIndex(index >= 0 ? index : 0);
    setIsOpen(true);
  }

  function chooseModel(modelId: T) {
    onSelectModel(modelId);
    setIsOpen(false);
    triggerRef.current?.focus();
  }

  function handleTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      openMenu(
        selectedIndex < 0
          ? 0
          : (selectedIndex +
              (event.key === "ArrowDown" ? 1 : options.length - 1)) %
              options.length,
      );
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (isOpen) setIsOpen(false);
      else openMenu();
    }
  }

  function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((index) =>
        (index + (event.key === "ArrowDown" ? 1 : options.length - 1)) %
        options.length,
      );
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      setActiveIndex(event.key === "Home" ? 0 : options.length - 1);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      const activeModel = options[activeIndex];
      if (activeModel) chooseModel(activeModel.id);
    } else if (event.key === "Escape") {
      event.preventDefault();
      setIsOpen(false);
      triggerRef.current?.focus();
    } else if (event.key === "Tab") {
      setIsOpen(false);
    }
  }

  return (
    <div
      className={`model-select-wrap ${isOpen ? "is-open" : ""}`}
      ref={selectRef}
    >
      <span className="model-orb">
        <Sparkles size={13} />
      </span>
      <span className="model-select-content">
        <span className="model-select-label">{label}</span>
        <button
          className="model-select-trigger"
          ref={triggerRef}
          type="button"
          aria-label={ariaLabel}
          aria-haspopup="listbox"
          aria-expanded={isOpen}
          aria-controls={optionsId}
          aria-activedescendant={
            isOpen ? `${idPrefix}-option-${activeIndex}` : undefined
          }
          disabled={options.length === 0 || disabled}
          onClick={() => (isOpen ? setIsOpen(false) : openMenu())}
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
        id={optionsId}
        role="listbox"
        aria-label={ariaLabel}
        aria-hidden={!isOpen}
        aria-activedescendant={
          isOpen ? `${idPrefix}-option-${activeIndex}` : undefined
        }
        tabIndex={-1}
        ref={menuRef}
        onKeyDown={handleMenuKeyDown}
      >
        {options.map((model, index) => (
          <div
            className={`model-select-option ${model.id === selectedModel ? "selected" : ""} ${index === activeIndex && isOpen ? "active" : ""}`}
            id={`${idPrefix}-option-${index}`}
            key={model.id}
            role="option"
            aria-selected={model.id === selectedModel}
            onClick={() => chooseModel(model.id)}
            onMouseEnter={() => setActiveIndex(index)}
          >
            <span>{model.display_name}</span>
            <small>{model.id}</small>
          </div>
        ))}
      </div>
    </div>
  );
}
