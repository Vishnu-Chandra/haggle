import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import api from "../services/api";

export default function Order() {
  const { id } = useParams(); // negotiation_id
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
  // Load Negotiation & Create Order on Mount
  // --------------------------------------------------
  useEffect(() => {
    async function initializeCheckout() {
      try {
        // 1. Fetch product catalog first to resolve product name/description
        const productsResponse = await api.get("/products/");
        
        // 2. Fetch negotiation audit to find the accepted offer price and product_id
        const auditResponse = await api.get(`/negotiations/${id}/audit`);
        const auditEvents = auditResponse.data.events;
        
        // Find negotiation details from DB
        const startEvent = auditEvents.find(e => e.event_type === "NEGOTIATION_STARTED");
        if (!startEvent) {
          throw new Error("Negotiation session is invalid or not started.");
        }
        
        const productId = startEvent.payload.product_id;
        const foundProduct = productsResponse.data.find(p => p.id === productId);
        if (!foundProduct) {
          throw new Error("Associated product not found in catalog.");
        }
        setProduct(foundProduct);

        // 3. Create the internal Order record
        const orderResponse = await api.post("/orders/", {
          negotiation_id: id,
          quantity: 1
        });
        const createdOrder = orderResponse.data;
        setOrder(createdOrder);

        // 4. Create the Razorpay Payment session
        const paymentResponse = await api.post(`/payments/orders/${createdOrder.id}`);
        setPaymentData(paymentResponse.data);

      } catch (err) {
        console.error(err);
        setError(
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
      description: `Payment for Order #${order.id}`,
      order_id: paymentData.razorpay_order_id,
      handler: async function (response) {
        setVerifying(true);
        try {
          const verifyResponse = await api.post("/payments/verify", {
            razorpay_order_id: response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature: response.razorpay_signature
          });
          
          if (verifyResponse.data.status === "SUCCESS") {
            setPaymentStatus("SUCCESS");
          } else {
            setPaymentStatus("FAILED");
            setError("Payment signature verification failed.");
          }
        } catch (err) {
          console.error(err);
          setPaymentStatus("FAILED");
          setError(err.response?.data?.detail || "Payment verification failed.");
        } finally {
          setVerifying(false);
          setProcessing(false);
        }
      },
      prefill: {
        name: "Demo User",
        email: "demo@haggle.com",
        contact: "9999999999"
      },
      theme: {
        color: "#2563EB"
      },
      modal: {
        ondismiss: function () {
          setProcessing(false);
        }
      }
    };

    try {
      const rzp = new window.Razorpay(options);
      rzp.open();
    } catch (err) {
      console.error(rzpError);
      setError("Unable to launch checkout modal.");
      setProcessing(false);
    }
  };

  // --------------------------------------------------
  // Simulate Sandbox Payment Success (For developer convenience)
  // --------------------------------------------------
  const simulatePaymentSuccess = async () => {
    if (!paymentData || !order) return;

    setVerifying(true);
    setProcessing(true);
    setError("");

    try {
      const verifyResponse = await api.post("/payments/verify", {
        razorpay_order_id: paymentData.razorpay_order_id,
        razorpay_payment_id: `pay_mock_${Math.random().toString(36).substring(2, 11)}`,
        razorpay_signature: "mock_signature_bypass_verified"
      });

      if (verifyResponse.data.status === "SUCCESS") {
        setPaymentStatus("SUCCESS");
      } else {
        setPaymentStatus("FAILED");
        setError("Sandbox payment simulation failed.");
      }
    } catch (err) {
      console.error(err);
      setPaymentStatus("FAILED");
      setError(err.response?.data?.detail || "Sandbox payment simulation failed.");
    } finally {
      setVerifying(false);
      setProcessing(false);
    }
  };

  // --------------------------------------------------
  // Loading State
  // --------------------------------------------------
  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-10 w-10 border-t-2 border-b-2 border-blue-500 mx-auto mb-4"></div>
          <p className="text-slate-400">Initializing secure checkout session...</p>
        </div>
      </div>
    );
  }

  // --------------------------------------------------
  // Error Page (If order setup failed)
  // --------------------------------------------------
  if (error && !order) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center px-6">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 max-w-md text-center">
          <div className="text-red-500 text-5xl mb-4">⚠️</div>
          <h2 className="text-2xl font-bold mb-2">Checkout Error</h2>
          <p className="text-slate-400 text-sm mb-6">{error}</p>
          <button
            onClick={() => navigate("/")}
            className="w-full bg-slate-800 hover:bg-slate-700 text-white px-5 py-3 rounded-xl font-semibold transition"
          >
            Back to Catalog
          </button>
        </div>
      </div>
    );
  }

  // --------------------------------------------------
  // Receipt Page (Success State)
  // --------------------------------------------------
  if (paymentStatus === "SUCCESS") {
    return (
      <div className="min-h-screen bg-slate-950 text-white">
        {/* Header */}
        <header className="bg-slate-900 border-b border-slate-800">
          <div className="max-w-6xl mx-auto px-6 py-5 flex items-center justify-between">
            <span className="text-2xl font-bold text-blue-400">HAGGLE</span>
            <span className="text-green-400 font-semibold text-sm flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-green-400 animate-pulse"></span>
              SECURE TRANSACTION COMPLETED
            </span>
          </div>
        </header>

        <main className="max-w-3xl mx-auto px-6 py-16">
          <div className="bg-slate-900 border border-slate-800 rounded-3xl overflow-hidden p-8 md:p-10 shadow-2xl">
            
            <div className="text-center mb-8">
              <div className="inline-flex items-center justify-center h-20 w-20 rounded-full bg-green-950 border border-green-500 text-green-400 text-4xl mb-4 shadow-lg shadow-green-950/50">
                ✓
              </div>
              <h1 className="text-3xl font-bold">Payment Successful!</h1>
              <p className="text-slate-400 mt-2">Thank you for your purchase. Your order has been placed successfully.</p>
            </div>

            <div className="border-t border-slate-800 pt-6 space-y-4">
              <div className="flex justify-between items-center text-sm">
                <span className="text-slate-400">Order ID</span>
                <span className="font-mono text-white">{order.id}</span>
              </div>
              <div className="flex justify-between items-center text-sm">
                <span className="text-slate-400">Negotiation ID</span>
                <span className="font-mono text-white">{id}</span>
              </div>
              <div className="flex justify-between items-center text-sm">
                <span className="text-slate-400">Payment Status</span>
                <span className="text-green-400 font-semibold uppercase">PAID</span>
              </div>
              <div className="flex justify-between items-center text-sm">
                <span className="text-slate-400">Order Status</span>
                <span className="text-blue-400 font-semibold uppercase">COMPLETED</span>
              </div>
            </div>

            <div className="border-t border-slate-800 mt-6 pt-6 bg-slate-950/40 rounded-xl p-5 border border-slate-800/60">
              <h3 className="font-semibold text-white mb-3">Item Details</h3>
              <div className="flex justify-between items-start">
                <div>
                  <h4 className="font-semibold text-lg">{product?.name}</h4>
                  <p className="text-xs text-slate-400 mt-0.5">{product?.brand}</p>
                </div>
                <div className="text-right">
                  <p className="font-bold text-lg">₹{Number(order.unit_price).toFixed(2)}</p>
                  <p className="text-xs text-slate-400 mt-0.5">Qty: {order.quantity}</p>
                </div>
              </div>
              <div className="border-t border-slate-800/80 mt-4 pt-4 flex justify-between items-center">
                <span className="font-semibold text-slate-400">Total Paid</span>
                <span className="text-2xl font-bold text-white">₹{Number(order.total_amount).toFixed(2)}</span>
              </div>
            </div>

            <div className="mt-8 flex flex-col md:flex-row gap-4">
              <button
                onClick={() => navigate(`/audit/${id}`)}
                className="flex-1 bg-blue-600 hover:bg-blue-700 text-white py-3.5 rounded-xl font-semibold transition"
              >
                View Negotiation Audit Trail
              </button>
              <button
                onClick={() => navigate("/")}
                className="flex-1 bg-slate-800 hover:bg-slate-750 border border-slate-700 text-white py-3.5 rounded-xl font-semibold transition"
              >
                Back to Catalog
              </button>
            </div>

          </div>
        </main>
      </div>
    );
  }

  // --------------------------------------------------
  // Checkout Checkout Page
  // --------------------------------------------------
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

      <main className="max-w-3xl mx-auto px-6 py-12">
        <h1 className="text-3xl font-bold mb-2">Secure Checkout</h1>
        <p className="text-slate-400 mb-8 text-sm">Complete payment securely for your negotiated deal.</p>

        <div className="bg-slate-900 border border-slate-800 rounded-3xl overflow-hidden shadow-2xl p-8">
          
          {/* Order Summary */}
          <div className="mb-8">
            <h2 className="text-xl font-bold border-b border-slate-800 pb-4 mb-4">Order Summary</h2>
            
            <div className="flex justify-between items-start">
              <div>
                <h3 className="text-xl font-semibold text-white">{product?.name}</h3>
                <p className="text-sm text-slate-400 mt-1">{product?.brand}</p>
                <p className="text-xs text-slate-500 mt-1">{product?.description}</p>
              </div>
              <div className="text-right">
                <span className="inline-block bg-green-950/60 border border-green-800 text-green-400 text-xs px-2.5 py-1 rounded-full font-semibold mb-2">
                  Negotiated Price
                </span>
                <p className="text-2xl font-bold text-white">₹{Number(order?.unit_price).toFixed(2)}</p>
                <p className="text-xs text-slate-400 mt-1">Quantity: {order?.quantity}</p>
              </div>
            </div>

            <div className="border-t border-slate-800 mt-6 pt-6 flex justify-between items-center">
              <span className="font-semibold text-slate-400">Total Amount Due</span>
              <span className="text-3xl font-bold text-blue-400">₹{Number(order?.total_amount).toFixed(2)}</span>
            </div>
          </div>

          {/* Error Message */}
          {error && (
            <div className="bg-red-950/40 border border-red-900 text-red-400 rounded-xl p-4 mb-6 text-sm">
              {error}
            </div>
          )}

          {/* Actions */}
          <div className="space-y-4">
            <button
              onClick={handlePayment}
              disabled={processing || verifying}
              className="w-full bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white py-4 rounded-xl font-semibold text-lg transition flex items-center justify-center gap-2"
            >
              {processing ? (
                <>
                  <div className="animate-spin rounded-full h-5 w-5 border-t-2 border-b-2 border-white"></div>
                  Launching Razorpay secure gateway...
                </>
              ) : verifying ? (
                <>
                  <div className="animate-spin rounded-full h-5 w-5 border-t-2 border-b-2 border-white"></div>
                  Verifying transaction signature...
                </>
              ) : (
                <>💳 Pay Securely with Razorpay</>
              )}
            </button>

            {/* Sandbox Simulation Mode Helper */}
            <div className="border-t border-slate-850 mt-6 pt-6">
              <p className="text-slate-500 text-xs mb-3 text-center uppercase tracking-wider font-semibold">Local Sandbox Dev Actions</p>
              <button
                type="button"
                onClick={simulatePaymentSuccess}
                disabled={processing || verifying}
                className="w-full bg-slate-800 hover:bg-slate-750 text-slate-300 py-3 rounded-xl font-medium text-sm transition"
              >
                ⚡ Simulate Sandbox Payment Success (Bypass Razorpay Modal)
              </button>
            </div>
          </div>

        </div>
      </main>
    </div>
  );
}
