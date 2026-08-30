import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api from "../services/api";

export default function Negotiate() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [product, setProduct] = useState(null);
  const [buyerPrice, setBuyerPrice] = useState("");
  const [buyerMessage, setBuyerMessage] = useState("");
  const [negotiationId, setNegotiationId] = useState(null);
  const [result, setResult] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [negotiating, setNegotiating] = useState(false);
  const [error, setError] = useState("");

  // Load product
  useEffect(() => {
    async function loadProduct() {
      try {
        const response = await api.get("/products/");

        const foundProduct = response.data.find(
          (product) => String(product.id) === String(id)
        );

        if (!foundProduct) {
          setError("Product not found.");
          return;
        }

        setProduct(foundProduct);
      } catch (err) {
        console.error(err);
        setError("Failed to load product.");
      } finally {
        setLoading(false);
      }
    }

    loadProduct();
  }, [id]);

  // Start negotiation
  const makeOffer = async () => {
    if (!buyerPrice || Number(buyerPrice) <= 0) {
      setError("Please enter a valid offer.");
      return;
    }

    setError("");
    setNegotiating(true);

    const price = Number(buyerPrice);
    const textMsg = buyerMessage.trim();

    setMessages([
      {
        actor: "BUYER_AGENT",
        text: textMsg
          ? `I can offer ₹${price.toFixed(2)}. ${textMsg}`
          : `I can offer ₹${price.toFixed(2)}.`
      }
    ]);

    try {
      const response = await api.post("/negotiations/", {
        product_id: id,
        buyer_price: price,
        quantity: 1,
        message: textMsg || undefined
      });

      const data = response.data;

      console.log("Negotiation response:", data);

      setNegotiationId(data.negotiation_id);
      setResult(data);
      setBuyerMessage(""); // clear message input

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
        "Negotiation failed."
      );
    } finally {
      setNegotiating(false);
    }
  };

  // Accept merchant counter
  const acceptCounter = async () => {
    if (!negotiationId || !result?.counter_price) {
      return;
    }

    setError("");
    setNegotiating(true);

    const acceptedPrice = Number(result.counter_price);

    setMessages((previous) => [
      ...previous,
      {
        actor: "BUYER_AGENT",
        text: `I'll accept ₹${acceptedPrice.toFixed(2)}.`
      }
    ]);

    try {
      const response = await api.post(
        `/negotiations/${negotiationId}/respond`,
        {
          product_id: id,
          buyer_price: acceptedPrice,
          quantity: 1
        }
      );

      const data = response.data;

      console.log("Negotiation response:", data);

      setResult(data);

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
        "Unable to accept the offer."
      );
    } finally {
      setNegotiating(false);
    }
  };

  // Reject offer
  const rejectOffer = async () => {
    if (!negotiationId) {
      return;
    }

    setError("");
    setNegotiating(true);

    setMessages((previous) => [
      ...previous,
      {
        actor: "BUYER_AGENT",
        text: "I decline this offer. I want to walk away."
      }
    ]);

    try {
      const response = await api.post(`/negotiations/${negotiationId}/reject`);
      setResult({ status: "REJECT", message: "Negotiation terminated." });

      setMessages((previous) => [
        ...previous,
        {
          actor: "MERCHANT_AGENT",
          text: "Negotiation closed. Thank you for your time."
        }
      ]);
    } catch (err) {
      console.error(err);
      setError(
        err.response?.data?.detail ||
        "Unable to reject the offer."
      );
    } finally {
      setNegotiating(false);
    }
  };

  // Submit custom counter offer
  const submitCounter = async () => {
    if (!negotiationId || !buyerPrice || Number(buyerPrice) <= 0) {
      setError("Please enter a valid counter-offer.");
      return;
    }

    setError("");
    setNegotiating(true);
    const counterPrice = Number(buyerPrice);
    const textMsg = buyerMessage.trim();

    setMessages((previous) => [
      ...previous,
      {
        actor: "BUYER_AGENT",
        text: textMsg
          ? `How about ₹${counterPrice.toFixed(2)}? ${textMsg}`
          : `How about ₹${counterPrice.toFixed(2)}?`
      }
    ]);

    try {
      const response = await api.post(
        `/negotiations/${negotiationId}/respond`,
        {
          product_id: id,
          buyer_price: counterPrice,
          quantity: 1,
          message: textMsg || undefined
        }
      );

      const data = response.data;
      console.log("Negotiation response:", data);

      setResult(data);
      setBuyerPrice(""); // clear price input
      setBuyerMessage(""); // clear message input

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
        "Negotiation failed."
      );
    } finally {
      setNegotiating(false);
    }
  };


  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center">
        Loading product...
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

  return (
    <div className="min-h-screen bg-slate-950 text-white">

      {/* Header */}

      <header className="bg-slate-900 border-b border-slate-800">
        <div className="max-w-6xl mx-auto px-6 py-5 flex items-center gap-12">

          <button
            onClick={() => navigate("/")}
            className="text-2xl font-bold text-blue-400"
          >
            HAGGLE
          </button>

          <button
            onClick={() => navigate("/")}
            className="font-semibold hover:text-blue-400"
          >
            Home
          </button>

        </div>
      </header>


      <main className="max-w-5xl mx-auto px-6 py-10">

        {/* Product */}

        <div className="mb-8">

          <p className="text-blue-400 font-semibold text-sm">
            AI-NATIVE COMMERCE
          </p>

          <h1 className="text-4xl font-bold mt-2">
            Negotiate {product.name}
          </h1>

          <p className="text-slate-400 mt-2">
            {product.description || "No description available."}
          </p>

          <div className="mt-5">
            <p className="text-sm text-slate-500">
              Original Price
            </p>

            <p className="text-3xl font-bold">
              ₹{product.price}
            </p>
          </div>

        </div>


        {/* Negotiation */}

        <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">

          <div className="px-6 py-5 border-b border-slate-800">

            <h2 className="text-2xl font-bold">
              AI Negotiation
            </h2>

            <p className="text-slate-400 mt-1">
              Buyer Agent ↔ Merchant Agent
            </p>

          </div>


          {/* Chat */}

          <div className="p-6 min-h-[350px] space-y-6">

            {messages.length === 0 && (
              <div className="text-center py-20">

                <div className="text-5xl mb-4">
                  🤝
                </div>

                <p className="text-xl font-semibold">
                  Ready to negotiate?
                </p>

                <p className="text-slate-500 mt-2">
                  Make an offer and let the merchant agent respond.
                </p>

              </div>
            )}


            {messages.map((message, index) => {

              const isBuyer =
                message.actor === "BUYER_AGENT";

              return (
                <div
                  key={index}
                  className={
                    isBuyer
                      ? "flex justify-end"
                      : "flex justify-start"
                  }
                >

                  <div className="max-w-xl">

                    <p
                      className={
                        isBuyer
                          ? "text-right text-xs text-blue-400 mb-2"
                          : "text-xs text-purple-400 mb-2"
                      }
                    >
                      {isBuyer
                        ? "BUYER AGENT"
                        : "MERCHANT AGENT"}
                    </p>

                    <div
                      className={
                        isBuyer
                          ? "bg-blue-600 rounded-2xl rounded-br-sm px-5 py-4"
                          : "bg-slate-800 border border-slate-700 rounded-2xl rounded-bl-sm px-5 py-4"
                      }
                    >
                      {message.text}
                    </div>

                  </div>

                </div>
              );
            })}

          </div>


          {/* Initial / Countering Input */}

          {(!result || result?.status === "COUNTER") && (

            <div className="border-t border-slate-800 p-6">

              <label className="block text-sm text-slate-400 mb-2">
                {result ? "Make a Counter Offer" : "Your Offer"}
              </label>

              <div className="flex flex-col md:flex-row gap-3">

                {/* Price Input */}
                <div className="relative md:w-48 w-full">

                  <span className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400">
                    ₹
                  </span>

                  <input
                    type="number"
                    min="1"
                    value={buyerPrice}
                    onChange={(e) =>
                      setBuyerPrice(e.target.value)
                    }
                    placeholder={result ? `Counter price` : "Offer price"}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-9 py-3 text-white outline-none focus:border-blue-500"
                  />

                </div>

                {/* Message Input */}
                <div className="relative flex-1 w-full">

                  <input
                    type="text"
                    value={buyerMessage}
                    onChange={(e) =>
                      setBuyerMessage(e.target.value)
                    }
                    placeholder="Add a message to the agent (optional)..."
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-3 text-white outline-none focus:border-blue-500"
                  />

                </div>

                {/* Submit Button */}
                <button
                  type="button"
                  onClick={result ? submitCounter : makeOffer}
                  disabled={negotiating}
                  className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 px-7 py-3 rounded-xl font-semibold whitespace-nowrap"
                >
                  {negotiating
                    ? "Negotiating..."
                    : result ? "Submit Counter" : "Make Offer"}
                </button>

              </div>

            </div>
          )}



          {/* Counter Actions (Accept/Reject) */}

          {result?.status === "COUNTER" && (

            <div className="border-t border-slate-800 p-6">

              <div className="bg-slate-800 border border-slate-700 rounded-xl p-6">

                <p className="text-sm text-blue-400 font-semibold">
                  MERCHANT COUNTER OFFER
                </p>

                <p className="text-4xl font-bold mt-2">
                  ₹{result.counter_price}
                </p>

                <p className="text-slate-400 mt-2">
                  {result.reason}
                </p>

                <div className="mt-6 flex gap-4">

                  <button
                    type="button"
                    onClick={acceptCounter}
                    disabled={negotiating}
                    className="bg-green-600 hover:bg-green-700 disabled:opacity-50 px-7 py-3 rounded-xl font-semibold"
                  >
                    {negotiating
                      ? "Processing..."
                      : `Accept ₹${result.counter_price}`}
                  </button>

                  <button
                    type="button"
                    onClick={rejectOffer}
                    disabled={negotiating}
                    className="bg-red-600 hover:bg-red-700 disabled:opacity-50 px-7 py-3 rounded-xl font-semibold"
                  >
                    Reject / Walk Away
                  </button>

                </div>

              </div>

            </div>
          )}


          {/* Rejected / Terminated */}

          {(result?.status === "REJECT" || result?.status === "REJECTED") && (

            <div className="border-t border-slate-800 p-6">

              <div className="bg-red-950/40 border border-red-800 rounded-xl p-6">

                <p className="text-red-400 font-semibold">
                  ✕ NEGOTIATION TERMINATED
                </p>

                <p className="text-slate-400 mt-3">
                  This negotiation session has been closed.
                </p>

                <button
                  type="button"
                  onClick={() => navigate("/")}
                  className="mt-6 bg-slate-800 hover:bg-slate-700 px-7 py-3 rounded-xl font-semibold"
                >
                  Back to Catalog
                </button>

              </div>

            </div>
          )}



          {/* Accepted */}

          {result?.status === "ACCEPT" && (

            <div className="border-t border-slate-800 p-6">

              <div className="bg-green-950/40 border border-green-800 rounded-xl p-6">

                <p className="text-green-400 font-semibold">
                  ✓ NEGOTIATION ACCEPTED
                </p>

                <p className="text-slate-400 mt-3">
                  Final negotiated price
                </p>

                <p className="text-4xl font-bold mt-1">
                  ₹{result.buyer_price}
                </p>

                <p className="text-slate-400 mt-3">
                  Discount: {result.discount_percent}%
                  {" • "}
                  Margin: {result.margin_percent}%
                </p>

                <button
                  type="button"
                  onClick={() =>
                    navigate(
                      `/order/${result.negotiation_id}`
                    )
                  }
                  className="mt-6 bg-green-600 hover:bg-green-700 px-7 py-3 rounded-xl font-semibold"
                >
                  Continue to Order →
                </button>

              </div>

            </div>
          )}


          {/* Error */}

          {error && (

            <div className="border-t border-slate-800 px-6 py-4">

              <div className="bg-red-950/40 border border-red-900 rounded-xl p-4">
                <p className="text-red-400">
                  {error}
                </p>
              </div>

            </div>
          )}

        </div>

      </main>

    </div>
  );
}