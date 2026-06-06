const API_URL = process.env.REACT_APP_API_URL || "http://localhost:8000";

/**
 * Stream a chat completion from the backend over SSE.
 *
 * @param {Array<{role: string, content: string}>} messages - full conversation history
 * @yields {{type: string, data: object}} parsed SSE events:
 *   text_delta {text}, tool_status {text}, product_cards {cards}, error {message}, done {}
 */
export async function* streamAIMessage(messages) {
  const res = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages }),
  });

  if (!res.ok || !res.body) {
    throw new Error(`Backend error (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // SSE frames are separated by a blank line.
    let sep;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const frame = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);

      let type = "message";
      let data = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) type = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (!data) continue;
      try {
        yield { type, data: JSON.parse(data) };
      } catch {
        // skip malformed frame
      }
    }
  }
}
