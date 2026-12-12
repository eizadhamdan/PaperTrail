import type { VectorSource } from "../../lib/api";

type PaperSourcesProps = {
  sources: VectorSource[];
};

export function PaperSources({ sources }: PaperSourcesProps) {
  return (
    <section className="retrieval-section">
      <h4>Retrieved papers</h4>
      {sources.length === 0 ? (
        <p className="retrieval-note">No papers were retrieved.</p>
      ) : (
        sources.map((source) => (
          <article className="retrieval-source" key={source.paper_id}>
            <strong>{source.title ?? "Untitled paper"}</strong>
            <span>
              [{source.paper_id}]
              {source.published ? ` · ${source.published}` : ""}
            </span>
            <p>{source.excerpt}</p>
          </article>
        ))
      )}
    </section>
  );
}
