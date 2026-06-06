import React, { useState, useEffect, useRef } from "react";
import "./App.css";
import ChatWindow from "./components/ChatWindow";
import Cart from "./components/Cart";
import ErrorBoundary from "./components/ErrorBoundary";

const CART_STORAGE_KEY = "ps_cart";

function loadCart() {
  try {
    const saved = JSON.parse(localStorage.getItem(CART_STORAGE_KEY));
    if (Array.isArray(saved)) return saved;
  } catch {
    // corrupted storage — start fresh
  }
  return [];
}

function App() {
  const [cartItems, setCartItems] = useState(loadCart);
  // Briefly pulses the cart button when the agent adds an item.
  const [cartPulse, setCartPulse] = useState(false);
  const pulseTimerRef = useRef(null);

  useEffect(() => {
    try {
      localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(cartItems));
    } catch {
      // storage full/unavailable — persistence is best-effort
    }
  }, [cartItems]);

  useEffect(() => () => clearTimeout(pulseTimerRef.current), []);

  // Items arrive from the agent's add_to_cart tool; merge repeats by PS number.
  const handleCartUpdate = (item) => {
    if (!item?.part_number) return;
    setCartPulse(true);
    clearTimeout(pulseTimerRef.current);
    pulseTimerRef.current = setTimeout(() => setCartPulse(false), 1200);
    setCartItems((prev) => {
      const existing = prev.find((i) => i.part_number === item.part_number);
      if (existing) {
        return prev.map((i) =>
          i.part_number === item.part_number
            ? {
                ...i,
                ...item,
                quantity: (i.quantity || 1) + (item.quantity || 1),
              }
            : i
        );
      }
      return [...prev, { ...item, quantity: item.quantity || 1 }];
    });
  };

  const handleCartRemove = (partNumber) =>
    setCartItems((prev) => prev.filter((i) => i.part_number !== partNumber));

  return (
    <div className="App">
      <div className="heading">
        <span className="brand">
          Part<span className="brand-accent">Select</span>
        </span>
        <span className="brand-tagline">
          Refrigerator &amp; Dishwasher Parts Assistant
        </span>
        <Cart items={cartItems} onRemove={handleCartRemove} pulse={cartPulse} />
      </div>
      <ErrorBoundary>
        <ChatWindow onCartUpdate={handleCartUpdate} />
      </ErrorBoundary>
    </div>
  );
}

export default App;
