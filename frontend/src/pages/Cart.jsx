import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useCart } from "../context/CartContext";
import api from "../services/api";

const API_BASE = "http://localhost:8000";

export default function Cart() {
  const { cart, removeFromCart, updateQuantity, clearCart, cartCount, cartTotal } = useCart();
  const navigate = useNavigate();
  const [checkingOut, setCheckingOut] = useState(false);
  const [error, setError] = useState("");

  // Calculate total negotiated & bundle savings across all cart items
  const totalSavings = cart.reduce((acc, item) => {
    if (item.originalPrice && item.originalPrice > item.price) {
      return acc + (item.originalPrice - item.price) * item.quantity;
    }
    return acc;
  }, 0);

  // Secure checkout handler
  async function handleCheckout(targetItem = null) {
    if (cart.length === 0) return;
    setCheckingOut(true);
    setError("");

    const item = targetItem || cart[0];

    try {
      if (item.type === "BUNDLE") {
        // 1. Authoritative Bundle Checkout
        const res = await fetch(`${API_BASE}/api/v1/checkout/bundles`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            bundle_id: item.id,
            quantity: item.quantity,
          }),
        });

        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          throw new Error(errData.detail || "Bundle checkout failed.");
        }

        const orderData = await res.json();
        removeFromCart(item.id);

        // 2. Launch Razorpay payment flow
        const payRes = await fetch(
          `${API_BASE}/api/v1/payments/orders/${orderData.order_id}`,
          { method: "POST" }
        );
        if (!payRes.ok) {
          navigate(`/order/${orderData.order_id}`);
          return;
        }

        const payData = await payRes.json();
        const options = {
          key: payData.razorpay_key_id,
          amount: payData.amount * 100,
          currency: payData.currency || "INR",
          name: "Haggle Commerce",
          description: `Purchase: ${item.name}`,
          order_id: payData.razorpay_order_id,
          handler: async function (response) {
            await fetch(`${API_BASE}/api/v1/payments/verify`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                razorpay_order_id: response.razorpay_order_id,
                razorpay_payment_id: response.razorpay_payment_id,
                razorpay_signature: response.razorpay_signature,
              }),
            });
            navigate(`/order/${orderData.order_id}`);
          },
          theme: { color: "#4f46e5" },
        };

        if (window.Razorpay) {
          const razorpay = new window.Razorpay(options);
          razorpay.open();
        } else {
          navigate(`/order/${orderData.order_id}`);
        }
      } else {
        // Standard item checkout
        const payload = {
          product_id: item.id,
          quantity: item.quantity,
        };
        if (item.negotiationId) {
          payload.negotiation_id = item.negotiationId;
        }

        const res = await api.post("/orders/", payload);
        removeFromCart(item.id);
        navigate(`/order/${res.data.id}`);
      }
    } catch (err) {
      console.error(err);
      setError(
        err.response?.data?.detail?.message ||
        err.response?.data?.detail ||
        err.message ||
        "Checkout failed. Please verify inventory and try again."
      );
    } finally {
      setCheckingOut(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
      {/* HEADER */}
      <header className="bg-slate-900 border-b border-slate-800 sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <Link
            to="/"
            className="text-xl font-extrabold text-blue-400 tracking-wider hover:text-blue-300 transition"
          >
            HAGGLE
          </Link>

          <div className="flex items-center gap-4">
            <Link
              to="/"
              className="text-slate-400 hover:text-slate-200 text-sm font-medium transition"
            >
              ← Back to Products
            </Link>
          </div>
        </div>
      </header>

      {/* MAIN */}
      <main className="max-w-5xl mx-auto px-6 py-10 flex-1 w-full">
        <div className="flex items-center justify-between mb-8">
          <div>
            <h1 className="text-3xl font-extrabold text-white">Your Shopping Cart</h1>
            <p className="text-slate-400 text-sm mt-1">
              {cartCount} item{cartCount !== 1 ? "s" : ""} in cart
            </p>
          </div>

          {cart.length > 0 && (
            <button
              onClick={clearCart}
              className="text-xs text-red-400 hover:text-red-300 font-semibold px-3 py-1.5 rounded-lg border border-red-900/50 hover:bg-red-950/30 transition"
            >
              Clear Cart
            </button>
          )}
        </div>

        {error && (
          <div className="mb-6 bg-red-950/60 border border-red-800 text-red-300 rounded-xl p-4 text-sm">
            {error}
          </div>
        )}

        {cart.length === 0 ? (
          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-12 text-center max-w-lg mx-auto shadow-xl">
            <div className="text-5xl mb-4">🛒</div>
            <h2 className="text-xl font-bold text-white mb-2">Your cart is empty</h2>
            <p className="text-slate-400 text-sm mb-6">
              Browse products and curated bundles to add items or negotiate special prices.
            </p>
            <button
              onClick={() => navigate("/")}
              className="bg-blue-600 hover:bg-blue-500 text-white font-bold py-3 px-6 rounded-xl transition shadow-lg"
            >
              Browse Products
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
            {/* Cart Items List */}
            <div className="lg:col-span-8 flex flex-col gap-4">
              {cart.map((item) => {
                const isBundle = item.type === "BUNDLE";
                const hasDiscount = item.originalPrice && item.originalPrice > item.price;

                return (
                  <div
                    key={item.id}
                    className={`bg-slate-900 border ${
                      isBundle
                        ? "border-purple-800/80 bg-purple-950/10"
                        : item.isNegotiated
                        ? "border-emerald-800/80 bg-emerald-950/10"
                        : "border-slate-800"
                    } rounded-2xl p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-6 shadow-md transition`}
                  >
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-1 flex-wrap">
                        {isBundle ? (
                          <span className="text-xs font-bold text-purple-300 bg-purple-950/80 border border-purple-700 px-2.5 py-0.5 rounded-full flex items-center gap-1">
                            <span>📦</span>
                            <span>{item.bundleType === "CROSS_MERCHANT" ? "Multi-Merchant Bundle" : "Exclusive Bundle"}</span>
                          </span>
                        ) : (
                          item.brand && (
                            <span className="text-xs font-bold text-blue-400 uppercase tracking-wider">
                              {item.brand}
                            </span>
                          )
                        )}

                        {item.isNegotiated && (
                          <span className="text-xs font-bold text-emerald-400 bg-emerald-950/80 border border-emerald-700 px-2.5 py-0.5 rounded-full flex items-center gap-1">
                            <span>🏷️</span>
                            <span>Negotiated Deal</span>
                          </span>
                        )}
                      </div>

                      <h3
                        onClick={() => navigate(isBundle ? `/bundles/${item.id}` : `/products/${item.id}`)}
                        className="text-lg font-bold text-white mt-0.5 hover:text-blue-300 cursor-pointer transition"
                        title="Click to view details"
                      >
                        {item.name}
                      </h3>

                      {isBundle && item.products && (
                        <div className="flex flex-wrap gap-1.5 mt-2">
                          {item.products.map((p, idx) => (
                            <span
                              key={p.id || idx}
                              className="text-[11px] bg-slate-800 border border-slate-700 text-slate-300 px-2 py-0.5 rounded-md"
                            >
                              {p.name}
                            </span>
                          ))}
                        </div>
                      )}

                      <div className="flex items-baseline gap-2 mt-2">
                        {hasDiscount ? (
                          <>
                            <span className="text-xs text-slate-500 line-through">
                              ₹{item.originalPrice.toFixed(2)}
                            </span>
                            <span className="text-sm font-bold text-emerald-400">
                              ₹{item.price.toFixed(2)} each
                            </span>
                            <span className="text-xs text-emerald-500 font-semibold">
                              (Save ₹{(item.originalPrice - item.price).toFixed(2)})
                            </span>
                          </>
                        ) : (
                          <span className="text-sm font-semibold text-slate-300">
                            ₹{item.price.toFixed(2)} each
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Quantity & Actions */}
                    <div className="flex items-center justify-between sm:justify-end gap-6 flex-wrap">
                      {/* Quantity Selector */}
                      <div className="flex items-center bg-slate-950 border border-slate-800 rounded-xl overflow-hidden">
                        <button
                          onClick={() => updateQuantity(item.id, item.quantity - 1)}
                          className="px-3 py-1.5 text-slate-300 hover:bg-slate-800 font-bold transition"
                          title="Decrease quantity"
                        >
                          -
                        </button>
                        <span className="px-3 py-1.5 font-bold text-white text-sm min-w-[2rem] text-center">
                          {item.quantity}
                        </span>
                        <button
                          onClick={() => updateQuantity(item.id, item.quantity + 1)}
                          className="px-3 py-1.5 text-slate-300 hover:bg-slate-800 font-bold transition"
                          title="Increase quantity"
                        >
                          +
                        </button>
                      </div>

                      {/* Total & Action Buttons */}
                      <div className="text-right min-w-[7.5rem] flex flex-col items-end gap-2">
                        <p className={`text-base font-extrabold ${isBundle ? "text-purple-300" : item.isNegotiated ? "text-emerald-400" : "text-white"}`}>
                          ₹{(item.price * item.quantity).toFixed(2)}
                        </p>

                        <div className="flex items-center gap-2">
                          {isBundle ? (
                            <button
                              type="button"
                              onClick={() => handleCheckout(item)}
                              className="bg-purple-600 hover:bg-purple-500 text-white text-xs font-bold px-3 py-1.5 rounded-lg transition shadow-md shadow-purple-900/20 flex items-center gap-1"
                              title="Checkout this bundle"
                            >
                              <span>Checkout →</span>
                            </button>
                          ) : item.negotiationId ? (
                            <button
                              type="button"
                              onClick={() => navigate(`/order/${item.negotiationId}`)}
                              className="bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold px-3 py-1.5 rounded-lg transition shadow-md shadow-emerald-900/20 flex items-center gap-1"
                              title="Checkout this negotiated deal"
                            >
                              <span>Order →</span>
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => navigate(`/negotiate/${item.id}`)}
                              className="bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold px-3 py-1.5 rounded-lg transition shadow-md shadow-blue-900/20 flex items-center gap-1"
                              title="Start AI negotiation on this item"
                            >
                              <span>💬</span>
                              <span>Haggle</span>
                            </button>
                          )}

                          <button
                            onClick={() => removeFromCart(item.id)}
                            className="text-xs text-red-400 hover:text-red-300 px-2 py-1.5 rounded-lg border border-red-900/40 hover:bg-red-950/20 font-medium transition"
                            title="Remove from cart"
                          >
                            Remove
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Order Summary */}
            <div className="lg:col-span-4">
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 sticky top-24 shadow-xl">
                <h2 className="text-lg font-bold text-white mb-4 border-b border-slate-800 pb-3">
                  Order Summary
                </h2>

                <div className="flex justify-between text-sm text-slate-400 mb-2">
                  <span>Subtotal</span>
                  <span className="font-semibold text-slate-200">
                    ₹{(cartTotal + totalSavings).toFixed(2)}
                  </span>
                </div>

                {totalSavings > 0 && (
                  <div className="flex justify-between text-sm text-emerald-400 mb-2 font-medium">
                    <span>Total Deal Savings</span>
                    <span>-₹{totalSavings.toFixed(2)}</span>
                  </div>
                )}

                <div className="flex justify-between text-sm text-slate-400 mb-4">
                  <span>Shipping</span>
                  <span className="font-semibold text-emerald-400">Free</span>
                </div>

                <div className="border-t border-slate-800 pt-4 mb-6 flex justify-between items-baseline">
                  <span className="text-base font-bold text-white">Estimated Total</span>
                  <span className="text-2xl font-black text-blue-400">₹{cartTotal.toFixed(2)}</span>
                </div>

                <button
                  onClick={() => handleCheckout()}
                  disabled={checkingOut}
                  className="w-full bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-bold py-3.5 px-4 rounded-xl transition shadow-lg mb-3"
                >
                  {checkingOut ? "Processing Checkout..." : "Proceed to Checkout"}
                </button>

                <button
                  onClick={() => navigate("/")}
                  className="w-full bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold py-2.5 px-4 rounded-xl text-sm transition"
                >
                  Continue Shopping
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
