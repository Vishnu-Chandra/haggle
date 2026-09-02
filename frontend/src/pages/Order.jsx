import { useEffect, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import api from "../services/api";

export default function Order() {
  const { id } = useParams(); // negotiation_id or order_id
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [product, setProduct] = useState(null);
  
  const [order, setOrder] = useState(null);
  const [paymentData, setPaymentData] = useState(null);
  const [processing, setProcessing] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [paymentStatus, setPaymentStatus] = useState("PENDING"); // PENDING, SUCCESS, FAILED

  // --------------------------------------------------
  // Load Negotiation / Order & Initialize Payment
  // --------------------------------------------------
  useEffect(() => {
    async function initializeCheckout() {
      try {
        setLoading(true);
        setError("");
        
        let createdOrder = null;
        let productId = null;
        
        // 1. Try to fetch as an existing Order ID first
        try {
          const orderRes = await api.get(`/orders/${id}`);
          if (orderRes.data && orderRes.data.id) {
            createdOrder = orderRes.data;
            productId = createdOrder.product_id;
          }
        } catch {
          // If 404, assume id is a negotiation_id
        }

        // 2. If not an existing order, resolve from negotiation_id
        if (!createdOrder) {
          const auditResponse = await api.get(`/negotiations/${id}/audit`);
          const auditEvents = auditResponse.data.events;
          
          const startEvent = auditEvents.find(e => e.event_type === "NEGOTIATION_STARTED");
          if (!startEvent) {
            throw new Error("Negotiation session is invalid or not started.");
          }
          
          productId = startEvent.payload.product_id;

          const acceptEvent = auditEvents.slice().reverse().find(e => 
            e.event_type === "OFFER_ACCEPTED" || 
            e.event_type === "BUNDLE_OFFER_GENERATED" ||
            e.event_type === "COUNTER_OFFER_GENERATED"
          );
          const negotiatedQuantity = Number(
            acceptEvent?.payload?.quantity || 
            startEvent?.payload?.quantity || 
            1
          );

          // Create the internal Order record using backend authority
          const orderResponse = await api.post("/orders/", {
            negotiation_id: id,
            product_id: productId,
            quantity: negotiatedQuantity
          });
          createdOrder = orderResponse.data;
        }

        setOrder(createdOrder);

        // Fetch product information for visual summary
        if (productId) {
          try {
            const prodRes = await api.get(`/products/${productId}`);
            setProduct(prodRes.data);
          } catch {
            // Fallback product details if needed
          }
        }

        // 3. Create the Razorpay Payment session
        const paymentResponse = await api.post(`/payments/orders/${createdOrder.id}`);
        setPaymentData(paymentResponse.data);

      } catch (err) {
        console.error(err);
        setError(
          err.response?.data?.detail?.message ||
          err.response?.data?.detail || 
          err.message || 
          "Failed to initialize checkout. Is negotiation accepted?"
        );
      } finally {
        setLoading(false);
      }
    }

    initializeCheckout();
  }, [id]);

  // --------------------------------------------------
  // Load Razorpay Script Dynamically
  // --------------------------------------------------
  const loadRazorpayScript = () => {
    return new Promise((resolve) => {
      if (window.Razorpay) {
        resolve(true);
        return;
      }
      const script = document.createElement("script");
      script.src = "https://checkout.razorpay.com/v1/checkout.js";
      script.onload = () => resolve(true);
      script.onerror = () => resolve(false);
      document.body.appendChild(script);
    });
  };

  // --------------------------------------------------
  // Launch Official Razorpay Modal
  // --------------------------------------------------
  const handlePayment = async () => {
    if (!paymentData || !order) return;

    setProcessing(true);
    setError("");

    const isLoaded = await loadRazorpayScript();
    if (!isLoaded) {
      setError("Failed to load secure Razorpay SDK. Please check your internet connection.");
      setProcessing(false);
      return;
    }

    const options = {
      key: paymentData.razorpay_key_id,
      amount: Math.round(Number(paymentData.amount) * 100), // in paise
      currency: paymentData.currency,
      name: "Haggle Store",
      description: `Order #${order.id.slice(0, 8)}`,
      order_id: paymentData.razorpay_order_id,
      handler: async function (response) {
        setProcessing(false);
        setVerifying(true);
        try {
          const verifyResponse = await api.post("/payments/verify", {
            razorpay_order_id: response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature: response.razorpay_signature,
          });

          if (verifyResponse.data.status === "SUCCESS") {
            setPaymentStatus("SUCCESS");
          } else {
            setPaymentStatus("FAILED");
            setError("Payment verification failed on server.");
          }
        } catch (err) {
          console.error(err);
          setPaymentStatus("FAILED");
          setError(
            err.response?.data?.detail || "Cryptographic signature verification failed."
          );
        } finally {
          setVerifying(false);
        }
      },
      prefill: {
        name: "Test Customer",
        email: "customer@example.com",
        contact: "9999999999",
      },
      theme: {
        color: "#2563eb",
      },
      modal: {
        ondismiss: function () {
          setProcessing(false);
        },
      },
    };

    const paymentObject = new window.Razorpay(options);
    paymentObject.on("payment.failed", function (response) {
      setProcessing(false);
      setPaymentStatus("FAILED");
      setError(`Payment Failed: ${response.error.description}`);
    });

    paymentObject.open();
  };

  // --------------------------------------------------
  // UI RENDER
  // --------------------------------------------------
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
      {/* Top Navbar */}
      <header className="bg-slate-900 border-b border-slate-800">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <Link
            to="/"
            className="text-xl font-extrabold text-blue-400 tracking-wider hover:text-blue-300 transition"
          >
            HAGGLE
          </Link>
          <div className="flex items-center gap-4 text-sm font-medium">
            <Link to="/" className="text-slate-400 hover:text-slate-200">
              Home
            </Link>
            <Link to="/cart" className="text-slate-400 hover:text-slate-200">
              Cart
            </Link>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="max-w-3xl mx-auto px-6 py-12 flex-1 w-full">
        {loading ? (
          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-12 text-center">
            <div className="animate-spin w-8 h-8 border-4 border-blue-500 border-t-transparent rounded-full mx-auto mb-4"></div>
            <p className="text-slate-400">Initializing secure backend order & payment gateway...</p>
          </div>
        ) : error && !order ? (
          <div className="bg-red-950/60 border border-red-800 text-red-300 rounded-2xl p-8 text-center shadow-xl">
            <p className="text-lg font-bold mb-2">Checkout Error</p>
            <p className="text-sm mb-6">{error}</p>
            <button
              onClick={() => navigate("/")}
              className="bg-slate-800 hover:bg-slate-700 text-white font-semibold px-5 py-2.5 rounded-xl transition"
            >
              ← Return Home
            </button>
          </div>
        ) : (
          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-8 lg:p-10 shadow-2xl">
            {/* Header Badge */}
            <div className="flex items-center justify-between border-b border-slate-800 pb-6 mb-6">
              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-blue-400 bg-blue-950/80 border border-blue-800 px-3 py-1 rounded-full">
                  Secure Checkout
                </span>
                <h1 className="text-2xl font-black text-white mt-3">
                  Order Summary
                </h1>
              </div>
              <div className="text-right">
                <span className="text-xs text-slate-400 block uppercase font-semibold">
                  Order Status
                </span>
                <span
                  className={`text-xs font-bold uppercase px-2.5 py-1 rounded-full inline-block mt-1 ${
                    paymentStatus === "SUCCESS"
                      ? "bg-emerald-950 text-emerald-400 border border-emerald-800"
                      : paymentStatus === "FAILED"
                      ? "bg-red-950 text-red-400 border border-red-800"
                      : "bg-amber-950 text-amber-400 border border-amber-800"
                  }`}
                >
                  {paymentStatus === "SUCCESS"
                    ? "PAID & RESERVED"
                    : paymentStatus === "FAILED"
                    ? "PAYMENT FAILED"
                    : "AWAITING PAYMENT"}
                </span>
              </div>
            </div>

            {/* Product & Financial Details (Backend Authoritative) */}
            <div className="space-y-4 mb-8">
              <div className="flex justify-between items-center py-2 border-b border-slate-800/60">
                <span className="text-slate-400 text-sm">Product</span>
                <span className="font-bold text-white text-base">
                  {product ? product.name : "Negotiated Item"}
                </span>
              </div>

              <div className="flex justify-between items-center py-2 border-b border-slate-800/60">
                <span className="text-slate-400 text-sm">Quantity</span>
                <span className="font-semibold text-slate-200">
                  {order.quantity} unit{order.quantity > 1 ? "s" : ""}
                </span>
              </div>

              <div className="flex justify-between items-center py-2 border-b border-slate-800/60">
                <span className="text-slate-400 text-sm">Unit Price (Authoritative)</span>
                <span className="font-semibold text-slate-200">
                  ₹{parseFloat(order.unit_price).toFixed(2)}
                </span>
              </div>

              <div className="flex justify-between items-baseline pt-4">
                <span className="text-base font-bold text-white">Total Amount Due</span>
                <span className="text-3xl font-black text-blue-400">
                  ₹{parseFloat(order.total_amount).toFixed(2)}
                </span>
              </div>
            </div>

            {/* Error in Payment */}
            {error && (
              <div className="bg-red-950/60 border border-red-800 text-red-300 rounded-xl p-4 mb-6 text-sm">
                {error}
              </div>
            )}

            {/* Action Buttons based on Status */}
            {paymentStatus === "SUCCESS" ? (
              <div className="bg-emerald-950/40 border border-emerald-800 rounded-2xl p-6 text-center space-y-4">
                <div className="text-4xl mb-2">🎉</div>
                <h3 className="text-xl font-bold text-emerald-400">
                  Payment Verified & Completed!
                </h3>
                <p className="text-sm text-slate-300">
                  Your inventory has been secured and order recorded.
                </p>
                <div className="pt-2 flex justify-center gap-4">
                  {order.negotiation_id && (
                    <button
                      onClick={() => navigate(`/audit/${order.negotiation_id}`)}
                      className="bg-blue-600 hover:bg-blue-500 text-white font-bold py-2.5 px-6 rounded-xl text-sm transition shadow-lg"
                    >
                      View Immutable Audit Logs →
                    </button>
                  )}
                  <button
                    onClick={() => navigate("/")}
                    className="bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold py-2.5 px-6 rounded-xl text-sm transition"
                  >
                    Back to Store
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <button
                  onClick={handlePayment}
                  disabled={processing || verifying}
                  className="w-full bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 active:scale-[0.99] disabled:opacity-50 text-white font-extrabold py-4 px-6 rounded-xl text-base transition shadow-xl flex items-center justify-center gap-2"
                >
                  {processing
                    ? "Connecting to Razorpay..."
                    : verifying
                    ? "Verifying Signature..."
                    : `Pay ₹${parseFloat(order.total_amount).toFixed(2)} via Razorpay`}
                </button>

                <p className="text-center text-xs text-slate-500">
                  🔒 Encrypted and verified via HMAC SHA256 Signature.
                </p>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
