import { useEffect, useState } from "react";
import { getGeminiModels, type GeminiModel } from "../lib/api";

const MODEL_STORAGE_KEY = "papertrail.geminiModel";
const LEGACY_MODEL_STORAGE_KEY = "scholargraph.geminiModel";

export function useModels(onError: (message: string) => void) {
  const [models, setModels] = useState<GeminiModel[]>([]);
  const [selectedModel, setSelectedModel] = useState("");

  useEffect(() => {
    let mounted = true;
    getGeminiModels()
      .then((catalog) => {
        if (!mounted) return;
        setModels(catalog.models);
        const savedModel =
          window.localStorage.getItem(MODEL_STORAGE_KEY) ??
          window.localStorage.getItem(LEGACY_MODEL_STORAGE_KEY);
        const preferredModel =
          savedModel && catalog.models.some(({ id }) => id === savedModel)
            ? savedModel
            : catalog.default_model;
        setSelectedModel(preferredModel);
        window.localStorage.setItem(MODEL_STORAGE_KEY, preferredModel);
        window.localStorage.removeItem(LEGACY_MODEL_STORAGE_KEY);
      })
      .catch((caught: unknown) => {
        if (mounted) {
          onError(
            caught instanceof Error
              ? caught.message
              : "Could not load available Gemini models.",
          );
        }
      });
    return () => {
      mounted = false;
    };
  }, [onError]);

  function chooseModel(modelId: string) {
    setSelectedModel(modelId);
    window.localStorage.setItem(MODEL_STORAGE_KEY, modelId);
  }

  return { models, selectedModel, chooseModel };
}
