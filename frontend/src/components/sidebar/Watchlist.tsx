import { useEffect, useState, type FormEvent } from "react";
import { Plus, Trash2 } from "lucide-react";
import {
  addWatchTopic,
  listWatchTopics,
  removeWatchTopic,
  type WatchTopic,
} from "../../lib/watchlist";

export function Watchlist() {
  const [topics, setTopics] = useState<WatchTopic[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  useEffect(() => {
    void listWatchTopics()
      .then(setTopics)
      .catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load watchlist."));
  }, []);

  async function addTopic(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = query.trim();
    if (trimmed.length < 3) {
      setError("Enter at least 3 characters.");
      return;
    }
    setBusyId("new");
    setError(null);
    try {
      const topic = await addWatchTopic(trimmed);
      setTopics((current) => [...current, topic]);
      setQuery("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not add topic.");
    } finally {
      setBusyId(null);
    }
  }

  async function deleteTopic(id: string) {
    setBusyId(id);
    setError(null);
    try {
      await removeWatchTopic(id);
      setTopics((current) => current.filter((topic) => topic.id !== id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not remove topic.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="watchlist">
      <div className="sidebar-section-label">
        <span>WATCHLIST</span>
        <span>{topics.length}/50</span>
      </div>
      <form className="watchlist-form" onSubmit={(event) => void addTopic(event)}>
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Add research topic"
          maxLength={300}
          disabled={busyId !== null}
        />
        <button type="submit" aria-label="Add watch topic" disabled={busyId !== null}>
          <Plus size={15} />
        </button>
      </form>
      {error && <div className="watchlist-error">{error}</div>}
      <div className="watchlist-items">
        {topics.map((topic) => (
          <div className="watchlist-item" key={topic.id}>
            <span title={topic.query}>{topic.label || topic.query}</span>
            <button
              type="button"
              aria-label={`Remove ${topic.query}`}
              onClick={() => void deleteTopic(topic.id)}
              disabled={busyId !== null}
            >
              <Trash2 size={13} />
            </button>
          </div>
        ))}
      </div>
    </section>
  );
}
