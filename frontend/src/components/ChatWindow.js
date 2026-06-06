import React, { useState, useEffect, useRef } from "react";
import "./ChatWindow.css";
import { streamAIMessage } from "../api/api";
import { marked } from "marked";
import ProductCard from "./ProductCard";
import SuggestedPrompts from "./SuggestedPrompts";
import TypingIndicator from "./TypingIndicator";

const DEFAULT_MESSAGES = [
  {
    role: "assistant",
    content:
      "Hi! I'm the PartSelect assistant. I can help you find **refrigerator and dishwasher parts**, check compatibility with your model, and walk you through installations and repairs.",
  },
];

function ChatWindow() {
  const [messages, setMessages] = useState(DEFAULT_MESSAGES);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [statusText, setStatusText] = useState("");

  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, statusText]);

  const handleSend = async (text) => {
    const trimmed = text.trim();
    if (!trimmed || isStreaming) return;

    // History sent to the backend: prior turns + the new user message (text only).
    const history = [...messages, { role: "user", content: trimmed }].map(
      ({ role, content }) => ({ role, content })
    );

    setMessages((prev) => [
      ...prev,
      { role: "user", content: trimmed },
      { role: "assistant", content: "", cards: [] },
    ]);
    setInput("");
    setIsStreaming(true);
    setStatusText("");

    const updateLast = (updater) =>
      setMessages((prev) => {
        const next = [...prev];
        next[next.length - 1] = updater(next[next.length - 1]);
        return next;
      });

    try {
      for await (const event of streamAIMessage(history)) {
        if (event.type === "text_delta") {
          setStatusText("");
          updateLast((m) => ({ ...m, content: m.content + event.data.text }));
        } else if (event.type === "tool_status") {
          setStatusText(event.data.text);
        } else if (event.type === "product_cards") {
          updateLast((m) => ({
            ...m,
            cards: [...(m.cards || []), ...event.data.cards],
          }));
        } else if (event.type === "error") {
          updateLast((m) => ({
            ...m,
            content: m.content || event.data.message,
          }));
        }
      }
    } catch (err) {
      updateLast((m) => ({
        ...m,
        content:
          m.content ||
          "I couldn't reach the assistant service. Make sure the backend is running and try again.",
      }));
    } finally {
      setIsStreaming(false);
      setStatusText("");
    }
  };

  const showSuggestions = messages.length <= 1;

  return (
    <div className="messages-container">
      {messages.map((message, index) => {
        const isLast = index === messages.length - 1;
        const showTyping =
          isLast && isStreaming && message.role === "assistant";
        return (
          <div key={index} className={`${message.role}-message-container`}>
            {(message.content || showTyping) && (
              <div className={`message ${message.role}-message`}>
                {message.content && (
                  <div
                    dangerouslySetInnerHTML={{
                      __html: marked(message.content),
                    }}
                  ></div>
                )}
                {showTyping && (
                  <TypingIndicator
                    statusText={message.content ? "" : statusText}
                  />
                )}
              </div>
            )}
            {message.cards && message.cards.length > 0 && (
              <div className="product-cards-row">
                {message.cards.map((part, i) => (
                  <ProductCard key={`${part.part_number}-${i}`} part={part} />
                ))}
              </div>
            )}
          </div>
        );
      })}

      {showSuggestions && (
        <SuggestedPrompts onSelect={handleSend} disabled={isStreaming} />
      )}

      <div ref={messagesEndRef} />

      <div className="input-area">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about refrigerator or dishwasher parts..."
          disabled={isStreaming}
          onKeyPress={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              handleSend(input);
              e.preventDefault();
            }
          }}
        />
        <button
          className="send-button"
          onClick={() => handleSend(input)}
          disabled={isStreaming || !input.trim()}
        >
          Send
        </button>
      </div>
    </div>
  );
}

export default ChatWindow;
