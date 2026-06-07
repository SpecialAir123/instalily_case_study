import React, { useState } from "react";
import "./Cart.css";

function parsePrice(price) {
  if (!price) return null;
  // Match a single well-formed amount ("$1,234.56" → 1234.56) instead of
  // stripping symbols, which silently mis-parses malformed strings.
  const match = String(price).match(/\d[\d,]*(?:\.\d{1,2})?/);
  if (!match) return null;
  const value = parseFloat(match[0].replace(/,/g, ""));
  return Number.isFinite(value) ? value : null;
}

/**
 * Header cart button + dropdown panel. The cart is populated by the agent's
 * add_to_cart tool (demo stub — checkout hands off to partselect.com).
 */
function Cart({ items, onRemove, pulse }) {
  const [open, setOpen] = useState(false);

  const count = items.reduce((sum, item) => sum + (item.quantity || 1), 0);
  const subtotal = items.reduce((sum, item) => {
    const price = parsePrice(item.price);
    return price === null ? sum : sum + price * (item.quantity || 1);
  }, 0);

  return (
    <div className="cart">
      <button
        className={`cart-button${pulse ? " cart-button-pulse" : ""}`}
        onClick={() => setOpen((o) => !o)}
        aria-label={`Cart, ${count} item${count === 1 ? "" : "s"}`}
      >
        Cart
        {count > 0 && <span className="cart-badge">{count}</span>}
      </button>

      {open && (
        <div className="cart-panel">
          {items.length === 0 ? (
            <div className="cart-empty">
              Your cart is empty — ask me to add a part!
            </div>
          ) : (
            <>
              <ul className="cart-items">
                {items.map((item) => (
                  <li key={item.part_number} className="cart-item">
                    <div className="cart-item-info">
                      <span className="cart-item-name">{item.name}</span>
                      <span className="cart-item-meta">
                        {item.part_number}
                        {item.quantity > 1 ? ` · ×${item.quantity}` : ""}
                        {item.price ? ` · ${item.price}` : ""}
                      </span>
                    </div>
                    <button
                      className="cart-item-remove"
                      onClick={() => onRemove(item.part_number)}
                      aria-label={`Remove ${item.name} from cart`}
                    >
                      ✕
                    </button>
                  </li>
                ))}
              </ul>
              <div className="cart-footer">
                {subtotal > 0 && (
                  <span className="cart-subtotal">
                    Subtotal: ${subtotal.toFixed(2)}
                  </span>
                )}
                <a
                  className="cart-checkout"
                  href="https://www.partselect.com/cart/"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Checkout on PartSelect
                </a>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

export default Cart;
