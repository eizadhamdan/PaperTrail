import { useEffect, useState } from "react";
import { checkApi } from "../lib/api";

export function useHealth() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [graphAvailable, setGraphAvailable] = useState<boolean | null>(null);

  useEffect(() => {
    let mounted = true;
    checkApi().then((health) => {
      if (!mounted) return;
      setApiOnline(health.apiAvailable);
      setGraphAvailable(health.graphAvailable);
    });
    return () => {
      mounted = false;
    };
  }, []);

  return { apiOnline, setApiOnline, graphAvailable, setGraphAvailable };
}
