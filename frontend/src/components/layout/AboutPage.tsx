import { Atom, Database, MessageSquareText, ShieldCheck } from "lucide-react";

export function AboutPage() {
  return (
    <section className="about-page">
      <div className="about-hero">
        <div className="about-mark"><Atom size={30} /></div>
        <div>
          <p className="about-eyebrow">ABOUT PAPERTRAIL</p>
          <h1>Research with connected evidence</h1>
        </div>
      </div>
      <p className="about-lead">
        PaperTrail is an academic research assistant that combines a knowledge
        graph with semantic search to find and explain relevant papers.
      </p>
      <div className="about-grid">
        <article>
          <MessageSquareText size={20} />
          <h2>Ask follow-up questions</h2>
          <p>Start a conversation naturally. PaperTrail keeps recent context and turns follow-ups into standalone research questions.</p>
        </article>
        <article>
          <Database size={20} />
          <h2>Search two ways</h2>
          <p>Use graph relationships for authors and methods, semantic search for abstract meaning, or both for broad research questions.</p>
        </article>
        <article>
          <ShieldCheck size={20} />
          <h2>Verify the evidence</h2>
          <p>Answers are grounded in reranked papers and checked against cited abstracts. Always review the original sources.</p>
        </article>
      </div>
      <div className="about-how">
        <h2>How to use PaperTrail</h2>
        <ol>
          <li>Choose a Gemini model from the top bar.</li>
          <li>Ask a specific question or select a suggested topic.</li>
          <li>Review the answer, sources, and retrieval details.</li>
          <li>Add useful research topics to the watchlist for automation.</li>
        </ol>
      </div>
    </section>
  );
}
