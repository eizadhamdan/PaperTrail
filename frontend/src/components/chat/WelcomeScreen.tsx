import { ArrowUp, BookOpen, Check } from "lucide-react";

const suggestions = [
  "What are the current approaches to retrieval-augmented generation?",
  "Find papers connecting graph neural networks and scientific discovery.",
  "Compare the methods used for long-context language models.",
];

type WelcomeScreenProps = {
  onChooseSuggestion: (suggestion: string) => void;
};

export function WelcomeScreen({ onChooseSuggestion }: WelcomeScreenProps) {
  return (
    <section className="welcome-view">
      <div className="welcome-eyebrow">
        <span className="eyebrow-line" /> YOUR RESEARCH, CONNECTED
      </div>
      <h1>
        Where should we
        <br />
        <em>begin?</em>
      </h1>
      <p className="welcome-copy">
        Ask a question across papers, methods, and research connections.
        PaperTrail brings your graph and literature together.
      </p>
      <div className="suggestion-heading">
        <span>START WITH A QUESTION</span>
        <BookOpen size={15} />
      </div>
      <div className="suggestion-list">
        {suggestions.map((suggestion, index) => (
          <button
            className="suggestion-card"
            key={suggestion}
            onClick={() => onChooseSuggestion(suggestion)}
            type="button"
          >
            <span className={`suggestion-index index-${index + 1}`}>
              0{index + 1}
            </span>
            <span>{suggestion}</span>
            <ArrowUp className="suggestion-arrow" size={15} />
          </button>
        ))}
      </div>
      <div className="capability-note">
        <Check size={14} />
        <span>Answers grounded in your indexed research library</span>
      </div>
    </section>
  );
}
