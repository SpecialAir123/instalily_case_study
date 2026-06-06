import React from "react";

/**
 * Catches render errors so a bad message/card can't white-screen the app.
 * Offers a reset that clears the persisted conversation and reloads.
 */
class ErrorBoundary extends React.Component {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  handleReset = () => {
    try {
      localStorage.removeItem("ps_messages");
    } catch {
      // storage unavailable — reload anyway
    }
    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      return (
        <div style={{ padding: "100px 20px", textAlign: "center" }}>
          <p>Something went wrong rendering the chat.</p>
          <button className="retry-button" onClick={this.handleReset}>
            Reset chat
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

export default ErrorBoundary;
