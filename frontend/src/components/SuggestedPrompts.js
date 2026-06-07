import React from "react";
import "./SuggestedPrompts.css";

const DEFAULT_PROMPTS = [
  "How can I install part number PS11752778?",
  "Is this part compatible with my WDT780SAEM1 model?",
  "The ice maker on my Whirlpool fridge is not working. How can I fix it?",
];

function SuggestedPrompts({
  onSelect,
  disabled,
  prompts = DEFAULT_PROMPTS,
  label = "Try asking:",
}) {
  return (
    <div className="suggested-prompts">
      <div className="suggested-prompts-label">{label}</div>
      <div className="suggested-prompts-chips">
        {prompts.map((prompt) => (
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
