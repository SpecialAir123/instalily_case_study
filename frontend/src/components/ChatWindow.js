import React, { useState, useEffect, useRef } from "react";
import "./ChatWindow.css";
import { streamAIMessage } from "../api/api";
import { marked } from "marked";
import DOMPurify from "dompurify";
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

const STORAGE_KEY = "ps_messages";

// Build the API-bound history from rendered messages. Error bubbles, stopped
// placeholders, and empty messages are UI artifacts — sending them would make
// the model treat its own error text as something it actually said (or 400 on
// empty content). Dropping a turn can leave two same-role messages adjacent,
// so consecutive same-role turns are coalesced.
function buildHistory(msgs) {
  const clean = msgs
    .filter((m) => !m.isError && !m.stopped && m.content !== "_Stopped._")
    .map(({ role, content }) => ({ role, content }))
    .filter((m) => m.content);
  return clean.reduce((acc, m) => {
    const last = acc[acc.length - 1];
    if (last && last.role === m.role) {
      last.content += `\n\n${m.content}`;
    } else {
      acc.push({ ...m });
    }
    return acc;
  }, []);
}

// Quick actions shown after the agent recommends specific parts, nudging the
// user toward the next step (the agent resolves "it" to the last shown part).
const FOLLOW_UP_PROMPTS = [
  "Add it to my cart",
  "Will it fit my model?",
  "How do I install it?",
];

// Restore the conversation from localStorage, dropping a trailing assistant
// placeholder left behind by a refresh mid-stream.
function loadMessages() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
    if (Array.isArray(saved) && saved.length > 0) {
      const last = saved[saved.length - 1];
      if (last.role === "assistant" && !last.content && !(last.cards || []).length) {
        saved.pop();
      }
      if (saved.length > 0) return saved;
    }
  } catch {
    // corrupted storage — start fresh
  }
  return DEFAULT_MESSAGES;
}

function ChatWindow({ onCartUpdate }) {
  const [messages, setMessages] = useState(loadMessages);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [statusText, setStatusText] = useState("");

  const messagesEndRef = useRef(null);
  const containerRef = useRef(null);
  // History of the most recent turn, kept so Retry can re-stream it.
  const lastHistoryRef = useRef(null);
  // Aborts the in-flight stream when the user hits Stop.
  const abortRef = useRef(null);
  // Follow the stream only while the user is already at the bottom.
  const stickToBottomRef = useRef(true);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(messages));
    } catch {
      // storage full/unavailable — persistence is best-effort
    }
  }, [messages]);

  const handleScroll = () => {
    const el = containerRef.current;
    if (!el) return;
    stickToBottomRef.current =
      el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  };

  useEffect(() => {
    if (stickToBottomRef.current) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, statusText]);

  const updateLast = (updater) =>
    setMessages((prev) => {
      const next = [...prev];
      next[next.length - 1] = updater(next[next.length - 1]);
      return next;
    });

  // Stream one turn into the trailing assistant placeholder message.
  const streamTurn = async (history) => {
    lastHistoryRef.current = history;
    setIsStreaming(true);
    setStatusText("");
    stickToBottomRef.current = true;
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      for await (const event of streamAIMessage(history, controller.signal)) {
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
        } else if (event.type === "cart_update") {
          onCartUpdate?.(event.data.item);
        } else if (event.type === "error") {
          updateLast((m) => ({
            ...m,
            isError: true,
            content: m.content || event.data.message,
          }));
        }
      }
    } catch (err) {
      if (err.name === "AbortError") {
        // User hit Stop — keep whatever streamed in, no error bubble. A
        // text-less placeholder gets a "stopped" marker so buildHistory
        // excludes it from future API requests.
        updateLast((m) =>
          m.content || (m.cards || []).length
            ? m
            : { ...m, content: "_Stopped._", stopped: true }
        );
      } else {
        updateLast((m) => ({
          ...m,
          isError: true,
          content:
            m.content ||
            "I couldn't reach the assistant service. Make sure the backend is running and try again.",
        }));
      }
    } finally {
      abortRef.current = null;
      setIsStreaming(false);
      setStatusText("");
    }
  };

  const handleStop = () => abortRef.current?.abort();

  const handleClear = () => {
    if (isStreaming) return;
    setMessages(DEFAULT_MESSAGES);
    lastHistoryRef.current = null;
  };

  const handleSend = async (text) => {
    const trimmed = text.trim();
    if (!trimmed || isStreaming) return;

    // History sent to the backend: prior turns + the new user message,
    // sanitized of error/stopped/empty UI artifacts.
    const history = buildHistory([...messages, { role: "user", content: trimmed }]);

    setMessages((prev) => [
      ...prev,
      { role: "user", content: trimmed },
      { role: "assistant", content: "", cards: [] },
    ]);
    setInput("");
    await streamTurn(history);
  };

  // Re-stream the failed turn into a fresh trailing assistant bubble.
  const handleRetry = async () => {
    if (isStreaming || !lastHistoryRef.current) return;
    updateLast(() => ({ role: "assistant", content: "", cards: [] }));
    await streamTurn(lastHistoryRef.current);
  };

  const showSuggestions = messages.length <= 1;

  // Offer follow-up actions once the last reply showed product cards.
  const lastMessage = messages[messages.length - 1];
  const showFollowUps =
    !isStreaming &&
    !showSuggestions &&
    lastMessage.role === "assistant" &&
    !lastMessage.isError &&
    (lastMessage.cards || []).length > 0;

  return (
    <div className="messages-container" ref={containerRef} onScroll={handleScroll}>
      {messages.map((message, index) => {
        const isLast = index === messages.length - 1;
        const showTyping =
          isLast && isStreaming && message.role === "assistant";
        return (
          <div key={index} className={`${message.role}-message-container`}>
            {(message.content || showTyping) && (
              <div
                className={`message ${message.role}-message${
                  message.isError ? " error-message" : ""
                }`}
              >
                {message.content && (
                  <div
                    dangerouslySetInnerHTML={{
                      __html: DOMPurify.sanitize(marked(message.content)),
                    }}
                  ></div>
                )}
                {message.isError && isLast && (
                  <button
                    className="retry-button"
                    onClick={handleRetry}
                    disabled={isStreaming}
                  >
                    Retry
                  </button>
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

      {showFollowUps && (
        <SuggestedPrompts
          prompts={FOLLOW_UP_PROMPTS}
          label="Quick actions:"
          onSelect={handleSend}
          disabled={isStreaming}
        />
      )}

      <div ref={messagesEndRef} />

      <div className="input-area">
        {messages.length > 1 && !isStreaming && (
          <button
            className="clear-chat-button"
            onClick={handleClear}
            aria-label="Clear chat"
            title="Clear chat"
          >
            ↺
          </button>
        )}
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about refrigerator or dishwasher parts..."
          disabled={isStreaming}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              handleSend(input);
              e.preventDefault();
            }
          }}
        />
        {isStreaming ? (
          <button className="send-button stop-button" onClick={handleStop}>
            Stop
          </button>
        ) : (
          <button
            className="send-button"
            onClick={() => handleSend(input)}
            disabled={!input.trim()}
          >
            Send
          </button>
        )}
      </div>
    </div>
  );
}

export default ChatWindow;
