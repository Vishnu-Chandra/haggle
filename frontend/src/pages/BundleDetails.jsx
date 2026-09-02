import React, { useEffect, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { useCart } from "../context/CartContext";

const API_BASE = "http://localhost:8000";

export default function BundleDetails() {
  const { bundleId } = useParams();
  const navigate = useNavigate();
  const { addBundleToCart } = useCart();

  const [bundle, setBundle] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [quantity, setQuantity] = useState(1);
  const [checkingOut, setCheckingOut] = useState(false);
  const [addedToast, setAddedToast] = useState(false);

  useEffect(() => {
    fetchBundle();
  }, [bundleId]);

  async function fetchBundle() {
    try {
      setLoading(true);
      setError(null);
      const res = await fetch(`${API_BASE}/api/v1/bundles/${bundleId}`);
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Bundle not found or unavailable.");
      }
      const data = await res.json();
      setBundle(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function handleAddToCart() {
    if (!bundle || !bundle.available) return;
    addBundleToCart(bundle, quantity);
    setAddedToast(true);
    setTimeout(() => setAddedToast(false), 3000);
  }

  async function handleBuyNow() {
    if (!bundle || !bundle.available) return;
    try {
      setCheckingOut(true);
      setError(null);

      // 1. Checkout Bundle Authoritatively
      const checkoutRes = await fetch(`${API_BASE}/api/v1/checkout/bundles`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          bundle_id: bundle.id,
          quantity: quantity,
        }),
      });

      if (!checkoutRes.ok) {
        const err = await checkoutRes.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to initialize bundle checkout.");
      }

      const orderData = await checkoutRes.json();

      // 2. Initialize Payment
      const payRes = await fetch(
        `${API_BASE}/api/v1/payments/orders/${orderData.order_id}`,
        { method: "POST" }
      );
      if (!payRes.ok) {
        throw new Error("Payment initialization failed.");
      }
      const payData = await payRes.json();

      // 3. Launch Razorpay Modal
      const options = {
        key: payData.razorpay_key_id,
        amount: payData.amount * 100,
        currency: payData.currency || "INR",
        name: "Haggle Commerce",
        description: `Purchase: ${bundle.name}`,
        order_id: payData.razorpay_order_id,
        handler: async function (response) {
          try {
            const verifyRes = await fetch(`${API_BASE}/api/v1/payments/verify`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                razorpay_order_id: response.razorpay_order_id,
                razorpay_payment_id: response.razorpay_payment_id,
                razorpay_signature: response.razorpay_signature,
              }),
            });

            if (verifyRes.ok) {
              navigate("/order-success", {
                state: {
                  orderId: orderData.order_id,
                  totalAmount: orderData.total_amount,
                  isBundle: true,
                },
              });
            } else {
              alert("Payment verification failed. Please contact support.");
            }
          } catch (e) {
            console.error("Verification error:", e);
          }
        },
        theme: {
          color: "#4f46e5",
        },
      };

      const razorpay = new window.Razorpay(options);
      razorpay.open();
    } catch (err) {
      setError(err.message);
    } finally {
      setCheckingOut(false);
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin"></div>
          <p className="text-slate-400 font-medium tracking-wide">Loading exclusive bundle deal...</p>
        </div>
      </div>
    );
  }

  if (error && !bundle) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center shadow-2xl">
          <div className="w-16 h-16 bg-red-500/10 text-red-400 rounded-full flex items-center justify-center mx-auto mb-4 text-2xl font-bold">
            !
          </div>
          <h2 className="text-2xl font-bold text-slate-100 mb-2">Bundle Unavailable</h2>
          <p className="text-slate-400 mb-6">{error}</p>
          <button
            onClick={() => navigate("/catalog")}
            className="px-6 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white font-medium rounded-xl transition"
          >
            Explore Catalog
          </button>
        </div>
      </div>
    );
  }

  const origPrice = parseFloat(bundle?.original_price || 0);
  const bundlePrice = parseFloat(bundle?.bundle_price || 0);
  const savings = parseFloat(bundle?.savings || 0);
  const discountPct = parseFloat(bundle?.discount_percent || 0);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 py-10 px-4 sm:px-6 lg:px-8">
      <div className="max-w-6xl mx-auto space-y-8">
        {/* Navigation Breadcrumb */}
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <Link to="/catalog" className="hover:text-indigo-400 transition">Catalog</Link>
          <span>/</span>
          <span className="text-slate-200 font-medium truncate">{bundle?.name}</span>
        </div>

        {/* Hero Header */}
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-indigo-950 via-slate-900 to-purple-950 border border-indigo-500/20 p-8 sm:p-10 shadow-2xl">
          <div className="absolute top-0 right-0 w-96 h-96 bg-indigo-500/10 rounded-full blur-3xl pointer-events-none"></div>
          
          <div className="relative z-10 flex flex-wrap items-center justify-between gap-6">
            <div className="space-y-3 max-w-2xl">
              <div className="flex items-center gap-3">
                <span className="px-3 py-1 bg-indigo-500/20 border border-indigo-500/40 text-indigo-300 text-xs font-semibold rounded-full uppercase tracking-wider">
                  {bundle?.bundle_type === "CROSS_MERCHANT" ? "Multi-Merchant Bundle" : "Merchant Exclusive Bundle"}
                </span>
                <span className="px-3 py-1 bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 text-xs font-bold rounded-full">
                  Save {discountPct}% (₹{savings.toLocaleString("en-IN")})
                </span>
              </div>
              <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                {bundle?.name}
              </h1>
              <p className="text-slate-300 text-sm sm:text-base leading-relaxed">
                Curated commerce bundle combining top-rated products at guaranteed bulk discounted pricing.
              </p>
            </div>

            {/* Price Badge */}
            <div className="bg-slate-900/80 backdrop-blur-md border border-slate-700/60 rounded-2xl p-6 text-right min-w-[220px] shadow-xl">
              <div className="text-xs text-slate-400 line-through">
                Original: ₹{origPrice.toLocaleString("en-IN")}
              </div>
              <div className="text-3xl font-black text-emerald-400">
                ₹{bundlePrice.toLocaleString("en-IN")}
              </div>
              <div className="text-xs text-indigo-300 mt-1 font-medium">
                Instant ₹{savings.toLocaleString("en-IN")} savings
              </div>
            </div>
          </div>
        </div>

        {/* Global Error Banner if any */}
        {error && (
          <div className="p-4 bg-red-500/10 border border-red-500/30 rounded-2xl text-red-300 text-sm">
            {error}
          </div>
        )}

        {/* Content Layout */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* Products Breakdown (Left 2 cols) */}
          <div className="lg:col-span-2 space-y-4">
            <h2 className="text-xl font-bold text-slate-100 flex items-center gap-2">
              <span>Included Products</span>
              <span className="text-sm font-normal text-slate-400">({bundle?.products?.length || 0} items)</span>
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {bundle?.products?.map((prod, idx) => (
                <div
                  key={prod.id || idx}
                  className="bg-slate-900/60 border border-slate-800 hover:border-indigo-500/40 rounded-2xl p-5 transition flex flex-col justify-between"
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span className="px-2 py-0.5 bg-slate-800 border border-slate-700 rounded-md">
                        Qty: {prod.quantity}
                      </span>
                      <span className="text-indigo-400 font-medium truncate max-w-[140px]">
                        🏪 {prod.merchant_name || "Official Partner"}
                      </span>
                    </div>

                    <h3 className="text-base font-semibold text-slate-100 line-clamp-2">
                      {prod.name}
                    </h3>
                  </div>

                  <div className="mt-4 pt-4 border-t border-slate-800/80 flex items-center justify-between">
                    <div>
                      <div className="text-xs text-slate-400">Individual Price</div>
                      <div className="text-sm font-bold text-slate-200">
                        ₹{parseFloat(prod.price || 0).toLocaleString("en-IN")}
                      </div>
                    </div>

                    <Link
                      to={`/product/${prod.id}`}
                      className="text-xs text-indigo-400 hover:text-indigo-300 font-medium flex items-center gap-1"
                    >
                      View Details →
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Checkout & Summary Sidebar (Right col) */}
          <div className="space-y-6">
            <div className="bg-slate-900/80 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-6 sticky top-6">
              <h3 className="text-lg font-bold text-slate-100">Bundle Purchase</h3>

              {/* Real-time Inventory Status */}
              <div className="flex items-center gap-2.5 p-3.5 rounded-xl bg-slate-950/60 border border-slate-800">
                <span className={`w-3 h-3 rounded-full ${bundle?.available ? "bg-emerald-500 animate-pulse" : "bg-rose-500"}`}></span>
                <span className={`text-xs font-medium ${bundle?.available ? "text-emerald-400" : "text-rose-400"}`}>
                  {bundle?.available ? "In Stock — Ready for Instant Checkout" : (bundle?.availability_message || "Temporarily Out of Stock")}
                </span>
              </div>

              {/* Quantity Selector */}
              <div className="flex items-center justify-between pt-2">
                <label className="text-sm text-slate-300 font-medium">Bundle Quantity</label>
                <div className="flex items-center gap-3 bg-slate-950 border border-slate-800 rounded-xl p-1">
                  <button
                    disabled={quantity <= 1 || !bundle?.available}
                    onClick={() => setQuantity(Math.max(1, quantity - 1))}
                    className="w-8 h-8 flex items-center justify-center text-slate-300 hover:text-white disabled:opacity-30 rounded-lg hover:bg-slate-800 transition"
                  >
                    -
                  </button>
                  <span className="w-8 text-center font-bold text-sm text-slate-100">{quantity}</span>
                  <button
                    disabled={!bundle?.available}
                    onClick={() => setQuantity(quantity + 1)}
                    className="w-8 h-8 flex items-center justify-center text-slate-300 hover:text-white disabled:opacity-30 rounded-lg hover:bg-slate-800 transition"
                  >
                    +
                  </button>
                </div>
              </div>

              {/* Order Summary Calculations */}
              <div className="space-y-2 pt-4 border-t border-slate-800 text-sm">
                <div className="flex justify-between text-slate-400">
                  <span>Regular Total</span>
                  <span className="line-through">₹{(origPrice * quantity).toLocaleString("en-IN")}</span>
                </div>
                <div className="flex justify-between text-emerald-400">
                  <span>Bundle Discount ({discountPct}%)</span>
                  <span>-₹{(savings * quantity).toLocaleString("en-IN")}</span>
                </div>
                <div className="flex justify-between text-base font-bold text-slate-100 pt-3 border-t border-slate-800">
                  <span>Final Payable</span>
                  <span className="text-indigo-400 text-lg">₹{(bundlePrice * quantity).toLocaleString("en-IN")}</span>
                </div>
              </div>

              {/* Actions */}
              <div className="space-y-3 pt-2">
                <button
                  disabled={!bundle?.available || checkingOut}
                  onClick={handleBuyNow}
                  className="w-full py-3.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 text-white font-bold rounded-2xl shadow-lg shadow-indigo-500/25 transition disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
                >
                  {checkingOut ? (
                    <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
                  ) : (
                    <span>Buy Bundle Now</span>
                  )}
                </button>

                <button
                  disabled={!bundle?.available}
                  onClick={handleAddToCart}
                  className="w-full py-3 bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold rounded-2xl border border-slate-700 transition disabled:opacity-50"
                >
                  Add Bundle to Cart
                </button>
              </div>

              {/* Toast Feedback */}
              {addedToast && (
                <div className="p-3 bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 rounded-xl text-center text-xs font-semibold animate-fade-in">
                  ✓ Bundle added to your cart!
                </div>
              )}

              {/* Security Seal */}
              <div className="text-[11px] text-slate-500 text-center flex items-center justify-center gap-2 pt-2">
                <span>🔒 Secure Razorpay Checkout</span>
                <span>•</span>
                <span>⚡ Real-Time Stock Guaranteed</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
