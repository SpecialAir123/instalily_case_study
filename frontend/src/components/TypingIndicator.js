import React from "react";
import "./TypingIndicator.css";

function TypingIndicator({ statusText }) {
  return (
    <div className="typing-indicator">
      {statusText ? (
        <span className="typing-status-text">{statusText}</span>
      ) : (
        <span className="typing-dots">
          <span />
          <span />
          <span />
        </span>
      )}
    </div>
  );
}

export default TypingIndicator;
