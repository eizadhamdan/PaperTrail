import { useState } from "react";
import {
  DECISION_MODELS,
  type DecisionModelId,
} from "../lib/api";

const STORAGE_KEY = "papertrail.geminiDecisionModel";

function isDecisionModelId(value: string | null): value is DecisionModelId {
  return DECISION_MODELS.some((model) => model.id === value);
}

export function useDecisionModel() {
  const [selectedDecisionModel, setSelectedDecisionModel] =
    useState<DecisionModelId>(() => {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      return isDecisionModelId(saved) ? saved : "gemini-decision-2";
    });

  function chooseDecisionModel(modelId: DecisionModelId) {
    setSelectedDecisionModel(modelId);
    window.localStorage.setItem(STORAGE_KEY, modelId);
  }

  return { selectedDecisionModel, chooseDecisionModel };
}
