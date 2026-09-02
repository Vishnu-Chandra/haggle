import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import api from "../services/api";
import { useCart } from "../context/CartContext";

// ============================================================
// SAFE MARKDOWN RENDERER — no dangerouslySetInnerHTML
// ============================================================
function FormattedMessage({ text }) {
  if (!text) return null;

  const lines = text.split("\n");
  const elements = [];
  let key = 0;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];

    // Bullet point
    if (/^\s*[-*]\s/.test(line)) {
      elements.push(
        <li key={key++} style={{ marginLeft: "1rem", listStyleType: "disc" }}>
          {renderInline(line.replace(/^\s*[-*]\s/, ""))}
        </li>
      );
      continue;
    }

    // Empty line -> spacer
    if (line.trim() === "") {
      if (i > 0) {
        elements.push(<br key={key++} />);
      }
      continue;
    }

    elements.push(
      <span key={key++} style={{ display: "block" }}>
        {renderInline(line)}
      </span>
    );
  }

  return <>{elements}</>;
}

function renderInline(text) {
  // Bold: **text**, Italic: *text*
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (/^\*[^*]+\*$/.test(part)) {
      return <em key={i}>{part.slice(1, -1)}</em>;
    }
    return <span key={i}>{part}</span>;
  });
}

// ============================================================
// QUICK SUGGESTIONS per state
// ============================================================
function getQuickSuggestions(status, quantity) {
  const qty = quantity || 1;

  if (status === "COUNTER" || status === "COUNTERED") {
    return [
      "Can you do better?",
      "I'll accept.",
      "Let me make another offer.",
    ];
  }

  if (status === "BUNDLE_OFFER") {
    return [
      "I'll accept the bundle.",
      "Can you do better on the bundle?",
      "No thanks, I'll stick with the original.",
    ];
  }

  if (qty > 1) {
    return [
      `What's the price for ${qty}?`,
      "Can you do better?",
      `I'll buy ${qty} for ₹${qty * 1000}.`,
    ];
  }

  return [
    "What's your best price?",
    "Can I get a bundle discount?",
    "What if I buy 2?",
    "Can I get a quantity discount?",
  ];
}

// ============================================================
// CANCELLATION MODAL
// ============================================================
function CancelModal({ onKeep, onConfirm }) {
  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 50,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: "rgba(0,0,0,0.6)",
      }}
    >
      <div
        style={{
          backgroundColor: "#1e293b",
          border: "1px solid #334155",
          borderRadius: "1rem",
          padding: "2rem",
          maxWidth: "28rem",
          width: "90%",
        }}
      >
        <h3 style={{ fontSize: "1.125rem", fontWeight: 700, marginBottom: "0.5rem" }}>
          End this negotiation?
        </h3>
        <p style={{ color: "#94a3b8", marginBottom: "1.5rem" }}>
          Are you sure you want to end this negotiation? This cannot be undone.
        </p>
        <div style={{ display: "flex", gap: "0.75rem" }}>
          <button
            onClick={onKeep}
            style={{
              flex: 1,
              padding: "0.625rem",
              borderRadius: "0.75rem",
              border: "1px solid #475569",
              background: "transparent",
              color: "#e2e8f0",
              cursor: "pointer",
              fontWeight: 600,
            }}
          >
            Keep Negotiating
          </button>
          <button
            onClick={onConfirm}
            style={{
              flex: 1,
              padding: "0.625rem",
              borderRadius: "0.75rem",
              background: "#dc2626",
              color: "#fff",
              border: "none",
              cursor: "pointer",
              fontWeight: 600,
            }}
          >
            Cancel Negotiation
          </button>
        </div>
      </div>
    </div>
  );
}

// ============================================================
// MAIN COMPONENT
// ============================================================
export default function Negotiate() {
  const { id } = useParams();
  const navigate = useNavigate();
  const bottomRef = useRef(null);
  const textareaRef = useRef(null);
  const { cartCount, addToCart } = useCart();

  // Restore active negotiation session if navigating back
  const savedSession = (() => {
    try {
      const raw = sessionStorage.getItem(`haggle_session_${id}`);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  })();

  const [product, setProduct] = useState(null);
  const [negotiationId, setNegotiationId] = useState(savedSession?.negotiationId || null);
  const [messages, setMessages] = useState(savedSession?.messages || []);
  const [latestResult, setLatestResult] = useState(savedSession?.latestResult || null);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [showCancelModal, setShowCancelModal] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [cartNotice, setCartNotice] = useState(false);

  // Normalization of negotiation state
  const rawStatus = latestResult?.status ?? "ACTIVE";
  const negStatus = rawStatus === "ACCEPT" ? "ACCEPTED" : rawStatus;
  const isTerminated = ["ACCEPTED", "CANCELLED", "REJECTED"].includes(negStatus);
  const isActive = !isTerminated && negotiationId;

  // Authoritative financial values from backend response
  const acceptedQuantity = latestResult?.quantity || 1;
  const acceptedTotal = parseFloat(
    latestResult?.total_amount ?? latestResult?.buyer_price ?? 0
  );
  const acceptedUnitPrice = parseFloat(
    latestResult?.unit_price ?? (acceptedQuantity > 0 ? acceptedTotal / acceptedQuantity : 0)
  );

  // ============================================================
  // PERSIST NEGOTIATION STATE IN SESSION STORAGE
  // ============================================================
  useEffect(() => {
    if (negotiationId || messages.length > 0 || latestResult) {
      try {
        sessionStorage.setItem(
          `haggle_session_${id}`,
          JSON.stringify({
            negotiationId,
            messages,
            latestResult,
          })
        );
      } catch (e) {
        console.error("Failed to save negotiation session", e);
      }
    }
  }, [id, negotiationId, messages, latestResult]);

  // ============================================================
  // LOAD PRODUCT
  // ============================================================
  useEffect(() => {
    async function loadProduct() {
      try {
        const res = await api.get(`/products/${id}`);
        setProduct(res.data);
        // Only set default greeting message if there is no restored message history
        setMessages((prev) => {
          if (prev && prev.length > 0) return prev;
          return [
            {
              actor: "MERCHANT_AGENT",
              text: `Hi! I'm ready to negotiate the ${res.data.name}. Ask about price, quantity, bundles, or make an offer.`,
            },
          ];
        });
      } catch (err) {
        setError(err.response?.data?.detail || "Unable to load product.");
      } finally {
        setLoading(false);
      }
    }
    loadProduct();
  }, [id]);

  // ============================================================
  // AUTO SCROLL
  // ============================================================
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  // ============================================================
  // ENSURE NEGOTIATION SESSION
  // ============================================================
  const ensureNegotiation = useCallback(async () => {
    if (negotiationId) return negotiationId;
    const res = await api.post("/negotiations/start", {
      product_id: id,
      quantity: 1,
    });
    const newId = res.data.negotiation_id;
    setNegotiationId(newId);
    return newId;
  }, [negotiationId, id]);

  // ============================================================
  // SEND CHAT MESSAGE
  // ============================================================
  async function sendMessage() {
    const text = input.trim();
    if (!text || sending || isTerminated) return;

    setInput("");
    setError("");
    setSending(true);

    setMessages((prev) => [...prev, { actor: "BUYER_AGENT", text }]);

    try {
      const sessionId = await ensureNegotiation();
      const res = await api.post(`/negotiations/${sessionId}/chat`, {
        message: text,
      });

      const data = res.data;
      setLatestResult(data);
      setMessages((prev) => [
        ...prev,
        { actor: "MERCHANT_AGENT", text: data.message },
      ]);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (err.response?.status === 409) {
        setError(detail || "This negotiation is no longer active.");
        if (detail && detail.toLowerCase().includes("cancelled")) {
          setLatestResult((prev) => ({ ...prev, status: "CANCELLED" }));
        } else if (detail && detail.toLowerCase().includes("accepted")) {
          setLatestResult((prev) => ({ ...prev, status: "ACCEPTED" }));
        } else if (detail && detail.toLowerCase().includes("rejected")) {
          setLatestResult((prev) => ({ ...prev, status: "REJECTED" }));
        } else {
          setLatestResult((prev) => ({ ...prev, status: "CANCELLED" }));
        }
      } else {
        setError(detail || "Unable to send message.");
      }
    } finally {
      setSending(false);
    }
  }

  // ============================================================
  // ACCEPT COUNTER (regular counter offer)
  // ============================================================
  async function acceptCounter() {
    if (!negotiationId || !latestResult?.counter_price || isTerminated) return;

    setError("");
    setSending(true);

    const price = parseFloat(latestResult.counter_price);
    const qty = latestResult.quantity || 1;

    setMessages((prev) => [
      ...prev,
      { actor: "BUYER_AGENT", text: `I accept ₹${price.toFixed(2)}.` },
    ]);

    try {
      const res = await api.post(`/negotiations/${negotiationId}/respond`, {
        product_id: id,
        buyer_price: price,
        quantity: qty,
        message: `I accept the counter offer of ₹${price.toFixed(2)}.`,
      });

      const data = res.data;
      setLatestResult(data);
      setMessages((prev) => [
        ...prev,
        { actor: "MERCHANT_AGENT", text: data.message },
      ]);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (err.response?.status === 409) {
        setError(detail || "This offer is no longer valid.");
      } else {
        setError(detail || "Unable to accept offer.");
      }
    } finally {
      setSending(false);
    }
  }

  // ============================================================
  // ACCEPT BUNDLE OFFER
  // ============================================================
  async function acceptBundle() {
    if (!negotiationId || !latestResult?.bundle_price || isTerminated) return;

    setError("");
    setSending(true);

    const price = parseFloat(latestResult.bundle_price);

    setMessages((prev) => [
      ...prev,
      {
        actor: "BUYER_AGENT",
        text: `I accept the bundle offer of ₹${price.toFixed(2)}.`,
      },
    ]);

    try {
      const res = await api.post(`/negotiations/${negotiationId}/respond`, {
        product_id: id,
        buyer_price: price,
        quantity: 1,
        message: `I accept the bundle offer of ₹${price.toFixed(2)}.`,
      });

      const data = res.data;
      setLatestResult(data);
      setMessages((prev) => [
        ...prev,
        { actor: "MERCHANT_AGENT", text: data.message },
      ]);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (err.response?.status === 409) {
        setError(detail || "This bundle offer has expired or was replaced.");
      } else {
        setError(detail || "Unable to accept bundle offer.");
      }
    } finally {
      setSending(false);
    }
  }

  // ============================================================
  // REJECT / WALK AWAY
  // ============================================================
  async function rejectOffer() {
    if (!negotiationId || isTerminated) return;

    setError("");
    setSending(true);

    setMessages((prev) => [
      ...prev,
      { actor: "BUYER_AGENT", text: "I'll walk away." },
    ]);

    try {
      await api.post(`/negotiations/${negotiationId}/reject`);
      setLatestResult((prev) => ({ ...prev, status: "REJECTED" }));
      setMessages((prev) => [
        ...prev,
        {
          actor: "MERCHANT_AGENT",
          text: "Understood. Negotiation ended. No order will be created.",
        },
      ]);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to reject offer.");
    } finally {
      setSending(false);
    }
  }

  // ============================================================
  // CANCEL NEGOTIATION
  // ============================================================
  async function confirmCancel() {
    if (!negotiationId) {
      setShowCancelModal(false);
      try {
        sessionStorage.removeItem(`haggle_session_${id}`);
      } catch {}
      navigate("/");
      return;
    }

    setCancelling(true);
    try {
      await api.post(`/negotiations/${negotiationId}/cancel`);
      setLatestResult((prev) => ({ ...prev, status: "CANCELLED" }));
      setMessages((prev) => [
        ...prev,
        {
          actor: "MERCHANT_AGENT",
          text: "Negotiation cancelled. No order will be created.",
        },
      ]);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to cancel negotiation.");
    } finally {
      setCancelling(false);
      setShowCancelModal(false);
    }
  }

  // ============================================================
  // KEYBOARD HANDLER
  // ============================================================
  function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  }

  // ============================================================
  // LOADING / ERROR SCREENS
  // ============================================================
  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center font-sans">
        Loading...
      </div>
    );
  }

  if (!product) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center font-sans">
        {error || "Product not found"}
      </div>
    );
  }

  const suggestions = getQuickSuggestions(negStatus, latestResult?.quantity);
  const showCounter = negStatus === "COUNTER" && latestResult?.counter_price;
  const showBundle = negStatus === "BUNDLE_OFFER" && latestResult?.bundle_price;
  const showAccepted = negStatus === "ACCEPTED";
  const showCancelled = negStatus === "CANCELLED";
  const showRejected = negStatus === "REJECTED";

  // Composer visibility rules
  const showActiveComposer = !isTerminated;
  const showAcceptedComposer = negStatus === "ACCEPTED";

  // ============================================================
  // UI
  // ============================================================
  return (
    <div
      style={{
        minHeight: "100vh",
        background: "#020817",
        color: "#f1f5f9",
        display: "flex",
        flexDirection: "column",
        fontFamily: "'Inter', 'Segoe UI', sans-serif",
      }}
    >
      {/* CANCEL MODAL */}
      {showCancelModal && (
        <CancelModal
          onKeep={() => setShowCancelModal(false)}
          onConfirm={confirmCancel}
        />
      )}

      {/* ===================================================== */}
      {/* HEADER */}
      {/* ===================================================== */}
      <header
        style={{
          background: "#0f172a",
          borderBottom: "1px solid #1e293b",
          flexShrink: 0,
        }}
      >
        <div
          style={{
            maxWidth: "56rem",
            margin: "0 auto",
            padding: "1rem 1.5rem",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <button
            onClick={() => navigate("/")}
            style={{
              fontSize: "1.25rem",
              fontWeight: 800,
              color: "#60a5fa",
              background: "none",
              border: "none",
              cursor: "pointer",
              letterSpacing: "0.05em",
            }}
          >
            HAGGLE
          </button>

          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
            <button
              onClick={() => navigate("/")}
              style={{
                color: "#94a3b8",
                background: "none",
                border: "none",
                cursor: "pointer",
                fontSize: "0.875rem",
              }}
            >
              Home
            </button>

            <Link
              to="/cart"
              style={{
                color: "#cbd5e1",
                background: "#1e293b",
                border: "1px solid #334155",
                borderRadius: "0.5rem",
                padding: "0.375rem 0.75rem",
                fontSize: "0.8125rem",
                display: "inline-flex",
                alignItems: "center",
                gap: "0.375rem",
                textDecoration: "none",
                fontWeight: 600,
              }}
            >
              <span>🛒</span>
              {cartCount > 0 && (
                <span
                  style={{
                    background: "#2563eb",
                    color: "#fff",
                    borderRadius: "9999px",
                    padding: "0.1rem 0.4rem",
                    fontSize: "0.7rem",
                    fontWeight: 700,
                  }}
                >
                  {cartCount}
                </span>
              )}
            </Link>

            {/* Cancel button — only while active */}
            {isActive && (
              <button
                onClick={() => setShowCancelModal(true)}
                disabled={cancelling || sending}
                style={{
                  color: "#f87171",
                  background: "none",
                  border: "1px solid #7f1d1d",
                  borderRadius: "0.5rem",
                  padding: "0.375rem 0.75rem",
                  cursor: "pointer",
                  fontSize: "0.8125rem",
                  opacity: cancelling || sending ? 0.5 : 1,
                }}
              >
                Cancel Negotiation
              </button>
            )}
          </div>
        </div>
      </header>

      {/* ===================================================== */}
      {/* PRODUCT SUMMARY */}
      {/* ===================================================== */}
      <div
        style={{
          background: "#0f172a",
          borderBottom: "1px solid #1e293b",
          flexShrink: 0,
        }}
      >
        <div
          style={{
            maxWidth: "56rem",
            margin: "0 auto",
            padding: "1rem 1.5rem",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "1rem",
          }}
        >
          <div>
            <p style={{ color: "#60a5fa", fontSize: "0.6875rem", fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.1em" }}>
              AI-NATIVE NEGOTIATION
            </p>
            <h1
              onClick={() => navigate(`/products/${product.id}`)}
              style={{ fontSize: "1.25rem", fontWeight: 800, marginTop: "0.25rem", cursor: "pointer" }}
              title="Click to view full product details"
            >
              {product.name} <span style={{ fontSize: "0.75rem", color: "#60a5fa", fontWeight: 600 }}>ℹ️</span>
            </h1>
            {product.description && (
              <p style={{ color: "#64748b", fontSize: "0.8125rem", marginTop: "0.125rem" }}>
                {product.description}
              </p>
            )}
          </div>
          <div style={{ textAlign: "right", flexShrink: 0 }}>
            <p style={{ color: "#64748b", fontSize: "0.6875rem", textTransform: "uppercase", letterSpacing: "0.1em" }}>
              Listed Price
            </p>
            <p style={{ fontSize: "1.5rem", fontWeight: 800, color: "#f1f5f9" }}>
              ₹{parseFloat(product.price).toFixed(2)}
            </p>
            {latestResult?.quantity > 1 && (
              <p style={{ color: "#94a3b8", fontSize: "0.8125rem" }}>
                Qty: {latestResult.quantity}
              </p>
            )}
            {latestResult?.counter_price && !showAccepted && !showBundle && (
              <p style={{ color: "#a78bfa", fontSize: "0.8125rem", marginTop: "0.25rem" }}>
                Current offer: ₹{parseFloat(latestResult.counter_price).toFixed(2)}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* ===================================================== */}
      {/* CHAT AREA — takes all remaining height */}
      {/* ===================================================== */}
      <div
        style={{
          flex: 1,
          maxWidth: "56rem",
          width: "100%",
          margin: "0 auto",
          padding: "1rem 1.5rem",
          display: "flex",
          flexDirection: "column",
          minHeight: 0,
        }}
      >
        <div
          style={{
            flex: 1,
            background: "#0f172a",
            border: "1px solid #1e293b",
            borderRadius: "1rem",
            display: "flex",
            flexDirection: "column",
            overflow: "hidden",
          }}
        >
          {/* Chat sub-header */}
          <div
            style={{
              padding: "1rem 1.25rem",
              borderBottom: "1px solid #1e293b",
              flexShrink: 0,
            }}
          >
            <h2 style={{ fontWeight: 700, fontSize: "0.9375rem" }}>
              Merchant Negotiation Agent
            </h2>
            <p style={{ color: "#475569", fontSize: "0.8125rem", marginTop: "0.2rem" }}>
              Ask about price, bundles, quantity, or make an offer.
            </p>
          </div>

          {/* SCROLLABLE MESSAGE LIST */}
          <div
            style={{
              flex: 1,
              overflowY: "auto",
              padding: "1.25rem",
              display: "flex",
              flexDirection: "column",
              gap: "1rem",
            }}
          >
            {messages.map((msg, i) => {
              const isBuyer = msg.actor === "BUYER_AGENT";
              return (
                <div
                  key={i}
                  style={{
                    display: "flex",
                    justifyContent: isBuyer ? "flex-end" : "flex-start",
                  }}
                >
                  <div style={{ maxWidth: "75%" }}>
                    <p
                      style={{
                        fontSize: "0.6875rem",
                        fontWeight: 700,
                        textTransform: "uppercase",
                        letterSpacing: "0.06em",
                        marginBottom: "0.375rem",
                        color: isBuyer ? "#60a5fa" : "#a78bfa",
                        textAlign: isBuyer ? "right" : "left",
                      }}
                    >
                      {isBuyer ? "You" : "Merchant Agent"}
                    </p>
                    <div
                      style={{
                        background: isBuyer ? "#2563eb" : "#1e293b",
                        border: isBuyer ? "none" : "1px solid #334155",
                        borderRadius: isBuyer
                          ? "1rem 1rem 0.25rem 1rem"
                          : "1rem 1rem 1rem 0.25rem",
                        padding: "0.75rem 1rem",
                        fontSize: "0.9375rem",
                        lineHeight: 1.55,
                      }}
                    >
                      <FormattedMessage text={msg.text} />
                    </div>
                  </div>
                </div>
              );
            })}

            {/* Thinking indicator */}
            {sending && (
              <div style={{ display: "flex", justifyContent: "flex-start" }}>
                <div
                  style={{
                    background: "#1e293b",
                    border: "1px solid #334155",
                    borderRadius: "1rem 1rem 1rem 0.25rem",
                    padding: "0.75rem 1rem",
                    color: "#64748b",
                    fontSize: "0.875rem",
                    fontStyle: "italic",
                  }}
                >
                  Merchant is thinking...
                </div>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          {/* ================================================ */}
          {/* COUNTER OFFER CARD */}
          {/* ================================================ */}
          {showCounter && (
            <div
              style={{
                margin: "0 1rem 0.75rem",
                background: "#1e293b",
                border: "1px solid #6d28d9",
                borderRadius: "0.875rem",
                padding: "1rem 1.25rem",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "1rem",
              }}
            >
              <div>
                <p style={{ color: "#a78bfa", fontSize: "0.6875rem", fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.08em" }}>
                  MERCHANT COUNTER
                </p>
                <p style={{ fontSize: "1.5rem", fontWeight: 800, marginTop: "0.25rem" }}>
                  ₹{parseFloat(latestResult.counter_price).toFixed(2)}
                </p>
                {latestResult.quantity > 1 && (
                  <p style={{ color: "#94a3b8", fontSize: "0.8125rem", marginTop: "0.125rem" }}>
                    Total for {latestResult.quantity} unit{latestResult.quantity !== 1 ? "s" : ""}
                  </p>
                )}
                {latestResult.discount_percent && (
                  <p style={{ color: "#4ade80", fontSize: "0.8125rem", marginTop: "0.125rem" }}>
                    {parseFloat(latestResult.discount_percent).toFixed(1)}% discount
                  </p>
                )}
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                <button
                  onClick={acceptCounter}
                  disabled={sending}
                  style={{
                    background: "#16a34a",
                    color: "#fff",
                    border: "none",
                    borderRadius: "0.625rem",
                    padding: "0.5rem 1.25rem",
                    fontWeight: 700,
                    cursor: sending ? "not-allowed" : "pointer",
                    opacity: sending ? 0.5 : 1,
                    whiteSpace: "nowrap",
                  }}
                >
                  Accept ₹{parseFloat(latestResult.counter_price).toFixed(2)}
                </button>
                <button
                  onClick={rejectOffer}
                  disabled={sending}
                  style={{
                    background: "transparent",
                    color: "#f87171",
                    border: "1px solid #7f1d1d",
                    borderRadius: "0.625rem",
                    padding: "0.5rem 1.25rem",
                    fontWeight: 600,
                    cursor: sending ? "not-allowed" : "pointer",
                    opacity: sending ? 0.5 : 1,
                    whiteSpace: "nowrap",
                    fontSize: "0.875rem",
                  }}
                >
                  Reject / Walk Away
                </button>
              </div>
            </div>
          )}

          {/* ================================================ */}
          {/* BUNDLE OFFER CARD — With Clickable Product Cards */}
          {/* ================================================ */}
          {showBundle && (
            <div
              style={{
                margin: "0 1rem 0.75rem",
                background: "linear-gradient(135deg, #1e1b4b 0%, #1e293b 100%)",
                border: "1px solid #6d28d9",
                borderRadius: "0.875rem",
                padding: "1.25rem",
              }}
            >
              <p
                style={{
                  color: "#a78bfa",
                  fontSize: "0.6875rem",
                  fontWeight: 700,
                  textTransform: "uppercase",
                  letterSpacing: "0.1em",
                  marginBottom: "0.75rem",
                }}
              >
                🎁 Bundle Offer
              </p>

              {/* Clickable Bundle Products List */}
              {latestResult.bundle_products && (
                <div style={{ display: "flex", flexDirection: "column", gap: "0.625rem", marginBottom: "1rem" }}>
                  {latestResult.bundle_products.map((p, i) => (
                    <div key={p.id || i}>
                      {i > 0 && (
                        <div style={{ textAlign: "center", color: "#a78bfa", fontWeight: 800, margin: "0.25rem 0", fontSize: "1.125rem" }}>
                          +
                        </div>
                      )}
                      <div
                        onClick={() => p.id && navigate(`/products/${p.id}`)}
                        style={{
                          background: "rgba(15, 23, 42, 0.75)",
                          border: "1px solid #334155",
                          borderRadius: "0.75rem",
                          padding: "0.75rem 1rem",
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          cursor: p.id ? "pointer" : "default",
                          transition: "border-color 0.2s ease, background 0.2s ease",
                        }}
                        onMouseEnter={(e) => {
                          if (p.id) e.currentTarget.style.borderColor = "#60a5fa";
                        }}
                        onMouseLeave={(e) => {
                          if (p.id) e.currentTarget.style.borderColor = "#334155";
                        }}
                      >
                        <div>
                          <p style={{ fontWeight: 700, fontSize: "0.9375rem", color: "#f1f5f9" }}>
                            {p.name || p}
                          </p>
                          {p.price && (
                            <p style={{ color: "#94a3b8", fontSize: "0.8125rem", marginTop: "0.125rem" }}>
                              Original: ₹{parseFloat(p.price).toFixed(2)}
                            </p>
                          )}
                        </div>
                        {p.id && (
                          <span style={{ color: "#60a5fa", fontSize: "0.8125rem", fontWeight: 600, display: "flex", alignItems: "center", gap: "0.25rem" }}>
                            View product →
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Price and Actions */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap", gap: "1rem" }}>
                <div>
                  <p style={{ color: "#94a3b8", fontSize: "0.8125rem" }}>Bundle Price</p>
                  <p style={{ fontSize: "1.75rem", fontWeight: 800, color: "#f1f5f9" }}>
                    ₹{parseFloat(latestResult.bundle_price).toFixed(2)}
                  </p>
                  {latestResult.savings && (
                    <p style={{ color: "#4ade80", fontSize: "0.875rem", marginTop: "0.125rem" }}>
                      You save ₹{parseFloat(latestResult.savings).toFixed(2)}
                      {latestResult.discount_percent ? ` (${parseFloat(latestResult.discount_percent).toFixed(1)}%)` : ""}
                    </p>
                  )}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                  <button
                    onClick={acceptBundle}
                    disabled={sending}
                    style={{
                      background: "#16a34a",
                      color: "#fff",
                      border: "none",
                      borderRadius: "0.625rem",
                      padding: "0.625rem 1.5rem",
                      fontWeight: 700,
                      cursor: sending ? "not-allowed" : "pointer",
                      opacity: sending ? 0.5 : 1,
                      whiteSpace: "nowrap",
                    }}
                  >
                    Accept ₹{parseFloat(latestResult.bundle_price).toFixed(2)}
                  </button>
                  <button
                    onClick={rejectOffer}
                    disabled={sending}
                    style={{
                      background: "transparent",
                      color: "#f87171",
                      border: "1px solid #7f1d1d",
                      borderRadius: "0.625rem",
                      padding: "0.5rem 1.5rem",
                      fontWeight: 600,
                      cursor: sending ? "not-allowed" : "pointer",
                      opacity: sending ? 0.5 : 1,
                      fontSize: "0.875rem",
                      whiteSpace: "nowrap",
                    }}
                  >
                    Reject / Walk Away
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* ================================================ */}
          {/* ACCEPTED DEAL CARD */}
          {/* ================================================ */}
          {showAccepted && (
            <div
              style={{
                margin: "0 1rem 0.75rem",
                background: "rgba(20, 83, 45, 0.25)",
                border: "1px solid #15803d",
                borderRadius: "0.875rem",
                padding: "1.25rem",
              }}
            >
              <p style={{ color: "#4ade80", fontWeight: 700, fontSize: "1rem", marginBottom: "0.75rem" }}>
                ✓ Deal Accepted
              </p>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem 1.5rem", marginBottom: "1.25rem" }}>
                <div>
                  <p style={{ color: "#64748b", fontSize: "0.75rem", textTransform: "uppercase", letterSpacing: "0.05em" }}>Product</p>
                  <p style={{ fontWeight: 600, marginTop: "0.125rem" }}>{product.name}</p>
                </div>
                <div>
                  <p style={{ color: "#64748b", fontSize: "0.75rem", textTransform: "uppercase", letterSpacing: "0.05em" }}>Quantity</p>
                  <p style={{ fontWeight: 600, marginTop: "0.125rem" }}>{acceptedQuantity}</p>
                </div>
                <div>
                  <p style={{ color: "#64748b", fontSize: "0.75rem", textTransform: "uppercase", letterSpacing: "0.05em" }}>Unit Price</p>
                  <p style={{ fontWeight: 600, marginTop: "0.125rem", color: "#f1f5f9" }}>
                    ₹{acceptedUnitPrice.toFixed(2)}
                  </p>
                </div>
                <div>
                  <p style={{ color: "#64748b", fontSize: "0.75rem", textTransform: "uppercase", letterSpacing: "0.05em" }}>Total</p>
                  <p style={{ fontWeight: 700, fontSize: "1.25rem", marginTop: "0.125rem", color: "#4ade80" }}>
                    ₹{acceptedTotal.toFixed(2)}
                  </p>
                </div>
              </div>
              <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
                <button
                  onClick={() => navigate(`/order/${negotiationId}`)}
                  style={{
                    background: "#16a34a",
                    color: "#fff",
                    border: "none",
                    borderRadius: "0.75rem",
                    padding: "0.75rem 1.5rem",
                    fontWeight: 700,
                    cursor: "pointer",
                    fontSize: "0.9375rem",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "0.5rem",
                  }}
                >
                  Continue to Order →
                </button>

                <button
                  onClick={() => {
                    addToCart(product, acceptedQuantity, acceptedUnitPrice, negotiationId);
                    setCartNotice(true);
                  }}
                  style={{
                    background: "#1e293b",
                    color: "#60a5fa",
                    border: "1px solid #3b82f6",
                    borderRadius: "0.75rem",
                    padding: "0.75rem 1.25rem",
                    fontWeight: 700,
                    cursor: "pointer",
                    fontSize: "0.9375rem",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "0.5rem",
                  }}
                >
                  🛒 Add to Cart (₹{acceptedTotal.toFixed(2)})
                </button>
              </div>

              {cartNotice && (
                <div style={{ marginTop: "0.875rem", display: "flex", alignItems: "center", justifyContent: "space-between", background: "rgba(22, 163, 74, 0.2)", border: "1px solid #16a34a", borderRadius: "0.5rem", padding: "0.625rem 0.875rem" }}>
                  <span style={{ color: "#4ade80", fontSize: "0.8125rem", fontWeight: 600 }}>
                    ✓ Added to cart at negotiated price ₹{acceptedUnitPrice.toFixed(2)}!
                  </span>
                  <button
                    onClick={() => navigate("/cart")}
                    style={{ background: "none", border: "none", color: "#60a5fa", fontWeight: 700, fontSize: "0.8125rem", cursor: "pointer", textDecoration: "underline" }}
                  >
                    Go to Cart →
                  </button>
                </div>
              )}
            </div>
          )}

          {/* ================================================ */}
          {/* CANCELLED STATE */}
          {/* ================================================ */}
          {showCancelled && (
            <div
              style={{
                margin: "0 1rem 0.75rem",
                background: "rgba(71, 85, 105, 0.2)",
                border: "1px solid #475569",
                borderRadius: "0.875rem",
                padding: "1.25rem",
              }}
            >
              <p style={{ color: "#94a3b8", fontWeight: 700, marginBottom: "0.5rem" }}>
                Negotiation Cancelled
              </p>
              <p style={{ color: "#64748b", fontSize: "0.875rem", marginBottom: "1rem" }}>
                Negotiation cancelled. No order will be created.
              </p>
              <button
                onClick={() => navigate("/")}
                style={{
                  background: "#334155",
                  color: "#e2e8f0",
                  border: "none",
                  borderRadius: "0.75rem",
                  padding: "0.625rem 1.25rem",
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                ← Back to Products
              </button>
            </div>
          )}

          {/* ================================================ */}
          {/* REJECTED STATE */}
          {/* ================================================ */}
          {showRejected && (
            <div
              style={{
                margin: "0 1rem 0.75rem",
                background: "rgba(127, 29, 29, 0.2)",
                border: "1px solid #7f1d1d",
                borderRadius: "0.875rem",
                padding: "1.25rem",
              }}
            >
              <p style={{ color: "#f87171", fontWeight: 700, marginBottom: "0.5rem" }}>
                Negotiation Ended
              </p>
              <p style={{ color: "#64748b", fontSize: "0.875rem", marginBottom: "1rem" }}>
                Negotiation ended. No order will be created.
              </p>
              <button
                onClick={() => navigate("/")}
                style={{
                  background: "#334155",
                  color: "#e2e8f0",
                  border: "none",
                  borderRadius: "0.75rem",
                  padding: "0.625rem 1.25rem",
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                ← Back to Products
              </button>
            </div>
          )}

          {/* ================================================ */}
          {/* ERROR BANNER */}
          {/* ================================================ */}
          {error && (
            <div
              style={{
                margin: "0 1rem 0.5rem",
                background: "rgba(127, 29, 29, 0.3)",
                border: "1px solid #7f1d1d",
                borderRadius: "0.5rem",
                padding: "0.625rem 0.875rem",
                color: "#fca5a5",
                fontSize: "0.875rem",
              }}
            >
              {error}
            </div>
          )}

          {/* ================================================ */}
          {/* COMPOSER (Active or Read-Only for Accepted) */}
          {/* ================================================ */}
          {(showActiveComposer || showAcceptedComposer) && (
            <div
              style={{
                borderTop: "1px solid #1e293b",
                padding: "0.875rem 1rem",
                flexShrink: 0,
                background: "#0f172a",
              }}
            >
              {showAcceptedComposer && (
                <p style={{ color: "#4ade80", fontSize: "0.8125rem", fontWeight: 600, marginBottom: "0.5rem" }}>
                  This negotiation is complete.
                </p>
              )}

              {/* Phase 13: Quick Negotiation Prompt Chips */}
              {showActiveComposer && (
                <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.75rem" }}>
                  {[
                    "💬 Can you give me a better price?",
                    "📦 I'll buy 3 if you can offer a discount",
                    "🏷️ Can I bundle this with companion items?",
                    "💰 What is your best possible price?",
                  ].map((chip, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => {
                        setInput(chip.replace(/^[^\w]+/, "").trim());
                        if (textareaRef.current) textareaRef.current.focus();
                      }}
                      style={{
                        background: "#1e293b",
                        color: "#94a3b8",
                        border: "1px solid #334155",
                        borderRadius: "9999px",
                        padding: "0.25rem 0.625rem",
                        fontSize: "0.6875rem",
                        fontWeight: 600,
                        cursor: "pointer",
                        transition: "all 0.15s ease",
                      }}
                      onMouseEnter={(e) => {
                        e.currentTarget.style.color = "#f1f5f9";
                        e.currentTarget.style.borderColor = "#3b82f6";
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.color = "#94a3b8";
                        e.currentTarget.style.borderColor = "#334155";
                      }}
                    >
                      {chip}
                    </button>
                  ))}
                </div>
              )}

              {/* Input row */}
              <div style={{ display: "flex", gap: "0.625rem" }}>
                <textarea
                  ref={textareaRef}
                  value={showAcceptedComposer ? "" : input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder={
                    showAcceptedComposer
                      ? "Negotiation completed"
                      : "Ask for a better price, bundle deal, quantity discount..."
                  }
                  rows={2}
                  disabled={showAcceptedComposer || sending}
                  style={{
                    flex: 1,
                    background: showAcceptedComposer ? "#0b0f19" : "#1e293b",
                    border: "1px solid #334155",
                    borderRadius: "0.75rem",
                    padding: "0.625rem 0.875rem",
                    resize: "none",
                    outline: "none",
                    color: showAcceptedComposer ? "#64748b" : "#f1f5f9",
                    fontSize: "0.9375rem",
                    opacity: sending || showAcceptedComposer ? 0.7 : 1,
                    cursor: showAcceptedComposer ? "not-allowed" : "text",
                  }}
                />
                <button
                  onClick={sendMessage}
                  disabled={showAcceptedComposer || sending || !input.trim()}
                  style={{
                    background: showAcceptedComposer ? "#334155" : "#2563eb",
                    color: showAcceptedComposer ? "#94a3b8" : "#fff",
                    border: "none",
                    borderRadius: "0.75rem",
                    padding: "0 1.25rem",
                    fontWeight: 700,
                    cursor:
                      showAcceptedComposer || sending || !input.trim()
                        ? "not-allowed"
                        : "pointer",
                    opacity:
                      showAcceptedComposer || sending || !input.trim()
                        ? 0.5
                        : 1,
                    whiteSpace: "nowrap",
                  }}
                >
                  Send
                </button>
              </div>

              {/* Quick suggestions — hidden when accepted/terminated */}
              {!isTerminated && (
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    gap: "0.375rem",
                    marginTop: "0.625rem",
                  }}
                >
                  {suggestions.map((s) => (
                    <button
                      key={s}
                      onClick={() => setInput(s)}
                      disabled={sending}
                      style={{
                        background: "#1e293b",
                        color: "#94a3b8",
                        border: "1px solid #334155",
                        borderRadius: "0.5rem",
                        padding: "0.25rem 0.625rem",
                        fontSize: "0.75rem",
                        cursor: sending ? "not-allowed" : "pointer",
                        opacity: sending ? 0.5 : 1,
                      }}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
