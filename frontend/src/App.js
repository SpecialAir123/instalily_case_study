import React from "react";
import "./App.css";
import ChatWindow from "./components/ChatWindow";

function App() {
  return (
    <div className="App">
      <div className="heading">
        <span className="brand">
          Part<span className="brand-accent">Select</span>
        </span>
        <span className="brand-tagline">
          Refrigerator &amp; Dishwasher Parts Assistant
        </span>
      </div>
      <ChatWindow />
    </div>
  );
}

export default App;
