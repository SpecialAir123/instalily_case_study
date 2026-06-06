import React from "react";
import "./SuggestedPrompts.css";

const PROMPTS = [
  "How can I install part number PS11752778?",
  "Is part PS11752778 compatible with my WDT780SAEM1 model?",
  "The ice maker on my Whirlpool fridge is not working. How can I fix it?",
];

function SuggestedPrompts({ onSelect, disabled }) {
  return (
    <div className="suggested-prompts">
      <div className="suggested-prompts-label">Try asking:</div>
      <div className="suggested-prompts-chips">
        {PROMPTS.map((prompt) => (
          <button
            key={prompt}
            className="suggested-prompt-chip"
            onClick={() => onSelect(prompt)}
            disabled={disabled}
          >
            {prompt}
          </button>
        ))}
      </div>
    </div>
  );
}

export default SuggestedPrompts;
