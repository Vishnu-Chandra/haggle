import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api from "../services/api";

export default function Negotiate() {
  const { id } = useParams();
  const navigate = useNavigate();

  const bottomRef = useRef(null);

  const [product, setProduct] = useState(null);

  const [negotiationId, setNegotiationId] =
    useState(null);

  const [messages, setMessages] = useState([]);

  const [input, setInput] = useState("");

  const [latestResult, setLatestResult] =
    useState(null);

  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);

  const [error, setError] = useState("");

  // ======================================================
  // LOAD PRODUCT
  // ======================================================

  useEffect(() => {
    async function loadProduct() {
      try {
        const response = await api.get(
          `/products/${id}`
        );

        setProduct(response.data);

        setMessages([
          {
            actor: "MERCHANT_AGENT",
            text:
              `Hi! I'm ready to negotiate the ` +
              `${response.data.name}. ` +
              `You can ask about price, quantity, ` +
              `bundles, or make an offer.`
          }
        ]);

      } catch (err) {
        console.error(err);

        setError(
          err.response?.data?.detail ||
          "Unable to load product."
        );
      } finally {
        setLoading(false);
      }
    }

    loadProduct();
  }, [id]);

  // ======================================================
  // AUTO SCROLL
  // ======================================================

  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: "smooth"
    });
  }, [messages]);

  // ======================================================
  // TEMPORARY SESSION CREATION
  // ======================================================

  async function ensureNegotiation() {
    if (negotiationId) {
      return negotiationId;
    }

    const response = await api.post(
      "/negotiations/start",
      {
        product_id: id,
        quantity: 1
      }
    );

    const newId =
      response.data.negotiation_id;

    setNegotiationId(newId);

    return newId;
  }

  // ======================================================
  // SEND MESSAGE
  // ======================================================

  async function sendMessage() {
    const text = input.trim();

    if (!text || sending) {
      return;
    }

    setInput("");
    setError("");
    setSending(true);

    setMessages((previous) => [
      ...previous,
      {
        actor: "BUYER_AGENT",
        text
      }
    ]);

    try {
      const sessionId =
        await ensureNegotiation();

      const response = await api.post(
        `/negotiations/${sessionId}/chat`,
        {
          message: text
        }
      );

      const data = response.data;

      setLatestResult(data);

      setMessages((previous) => [
        ...previous,
        {
          actor: "MERCHANT_AGENT",
          text: data.message
        }
      ]);

    } catch (err) {
      console.error(err);

      setError(
        err.response?.data?.detail ||
        "Unable to send message."
      );
    } finally {
      setSending(false);
    }
  }

  // ======================================================
  // ACCEPT CURRENT COUNTER
  // ======================================================

  async function acceptCounter() {
    if (
      !negotiationId ||
      !latestResult?.counter_price
    ) {
      return;
    }

    setError("");
    setSending(true);

    const price = Number(
      latestResult.counter_price
    );

    setMessages((previous) => [
      ...previous,
      {
        actor: "BUYER_AGENT",
        text: `I accept ₹${price.toFixed(2)}.`
      }
    ]);

    try {
      const response = await api.post(
        `/negotiations/${negotiationId}/respond`,
        {
          product_id: id,
          buyer_price: price,
          quantity: 1,
          message:
            `I accept the counter offer of ₹${price.toFixed(2)}.`
        }
      );

      const data = response.data;

      setLatestResult(data);

      setMessages((previous) => [
        ...previous,
        {
          actor: "MERCHANT_AGENT",
          text: data.message
        }
      ]);

    } catch (err) {
      console.error(err);

      setError(
        err.response?.data?.detail ||
        "Unable to accept offer."
      );
    } finally {
      setSending(false);
    }
  }

  // ======================================================
  // KEYBOARD
  // ======================================================

  function handleKeyDown(event) {
    if (
      event.key === "Enter" &&
      !event.shiftKey
    ) {
      event.preventDefault();
      sendMessage();
    }
  }

  // ======================================================
  // LOADING
  // ======================================================

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center">
        Loading...
      </div>
    );
  }

  if (!product) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center">
        {error || "Product not found"}
      </div>
    );
  }

  // ======================================================
  // UI
  // ======================================================

  return (
    <div className="min-h-screen bg-slate-950 text-white">

      {/* HEADER */}

      <header className="bg-slate-900 border-b border-slate-800">

        <div className="max-w-6xl mx-auto px-6 py-5 flex items-center justify-between">

          <button
            onClick={() => navigate("/")}
            className="text-2xl font-bold text-blue-400"
          >
            HAGGLE
          </button>

          <button
            onClick={() => navigate("/")}
            className="text-slate-300 hover:text-white"
          >
            Home
          </button>

        </div>

      </header>


      <main className="max-w-5xl mx-auto px-6 py-8">

        {/* PRODUCT */}

        <div className="mb-6">

          <p className="text-blue-400 text-sm font-semibold">
            AI-NATIVE NEGOTIATION
          </p>

          <div className="flex items-end justify-between mt-2">

            <div>

              <h1 className="text-3xl font-bold">
                {product.name}
              </h1>

              <p className="text-slate-400 mt-2">
                {product.description}
              </p>

            </div>

            <div className="text-right">

              <p className="text-xs text-slate-500">
                LISTED PRICE
              </p>

              <p className="text-3xl font-bold">
                ₹{product.price}
              </p>

            </div>

          </div>

        </div>


        {/* CHAT CONTAINER */}

        <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">

          {/* CHAT HEADER */}

          <div className="px-6 py-4 border-b border-slate-800">

            <h2 className="font-semibold">
              Merchant Negotiation Agent
            </h2>

            <p className="text-sm text-slate-500 mt-1">
              Ask about price, bundles,
              quantity or product options.
            </p>

          </div>


          {/* MESSAGES */}

          <div className="h-[470px] overflow-y-auto p-6 space-y-6">

            {messages.map(
              (message, index) => {

                const buyer =
                  message.actor ===
                  "BUYER_AGENT";

                return (
                  <div
                    key={index}
                    className={
                      buyer
                        ? "flex justify-end"
                        : "flex justify-start"
                    }
                  >

                    <div className="max-w-[75%]">

                      <p
                        className={
                          buyer
                            ? "text-right text-xs text-blue-400 mb-2"
                            : "text-xs text-purple-400 mb-2"
                        }
                      >
                        {buyer
                          ? "BUYER"
                          : "MERCHANT AGENT"}
                      </p>

                      <div
                        className={
                          buyer
                            ? "bg-blue-600 rounded-2xl rounded-br-sm px-5 py-3"
                            : "bg-slate-800 border border-slate-700 rounded-2xl rounded-bl-sm px-5 py-3"
                        }
                      >
                        {message.text}
                      </div>

                    </div>

                  </div>
                );
              }
            )}

            {sending && (

              <div className="flex justify-start">

                <div className="bg-slate-800 border border-slate-700 rounded-2xl px-5 py-3 text-slate-400">

                  Merchant agent is thinking...

                </div>

              </div>

            )}

            <div ref={bottomRef} />

          </div>


          {/* COUNTER CARD */}

          {latestResult?.status ===
            "COUNTER" &&
            latestResult?.counter_price && (

              <div className="mx-6 mb-4 bg-slate-800 border border-slate-700 rounded-xl p-4 flex items-center justify-between">

                <div>

                  <p className="text-xs text-purple-400">
                    CURRENT COUNTER
                  </p>

                  <p className="text-2xl font-bold mt-1">
                    ₹
                    {
                      latestResult.counter_price
                    }
                  </p>

                </div>

                <button
                  onClick={acceptCounter}
                  disabled={sending}
                  className="bg-green-600 hover:bg-green-700 disabled:opacity-50 px-5 py-2.5 rounded-xl font-semibold"
                >
                  Accept Offer
                </button>

              </div>

            )}


          {/* ACCEPTED */}

          {latestResult?.status ===
            "ACCEPT" && (

              <div className="mx-6 mb-4 bg-green-950/30 border border-green-800 rounded-xl p-5">

                <p className="text-green-400 font-semibold">
                  ✓ Deal Accepted
                </p>

                <p className="text-slate-400 mt-2">
                  Final price
                </p>

                <p className="text-3xl font-bold">
                  ₹
                  {
                    latestResult.buyer_price
                  }
                </p>

                <button
                  onClick={() =>
                    navigate(
                      `/order/${negotiationId}`
                    )
                  }
                  className="mt-4 bg-green-600 hover:bg-green-700 px-6 py-3 rounded-xl font-semibold"
                >
                  Continue to Order →
                </button>

              </div>

            )}


          {/* ERROR */}

          {error && (

            <div className="mx-6 mb-4 bg-red-950/40 border border-red-900 rounded-xl p-3 text-red-400 text-sm">
              {error}
            </div>

          )}


          {/* INPUT */}

          {latestResult?.status !==
            "ACCEPT" && (

              <div className="border-t border-slate-800 p-4">

                <div className="flex gap-3">

                  <textarea
                    value={input}
                    onChange={(event) =>
                      setInput(
                        event.target.value
                      )
                    }
                    onKeyDown={
                      handleKeyDown
                    }
                    placeholder="Ask for a better price, bundle deal, quantity discount..."
                    rows={2}
                    disabled={sending}
                    className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-4 py-3 resize-none outline-none focus:border-blue-500 disabled:opacity-50"
                  />

                  <button
                    onClick={sendMessage}
                    disabled={
                      sending ||
                      !input.trim()
                    }
                    className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 px-6 rounded-xl font-semibold"
                  >
                    Send
                  </button>

                </div>

                <div className="flex flex-wrap gap-2 mt-3">

                  {[
                    "Can you do ₹4200?",
                    "Can I get a bundle discount?",
                    "What if I buy 2?",
                    "Do you have a better deal?"
                  ].map((suggestion) => (

                    <button
                      key={suggestion}
                      onClick={() =>
                        setInput(
                          suggestion
                        )
                      }
                      className="text-xs bg-slate-800 hover:bg-slate-700 text-slate-400 px-3 py-2 rounded-lg"
                    >
                      {suggestion}
                    </button>

                  ))}

                </div>

              </div>

            )}

        </div>

      </main>

    </div>
  );
}