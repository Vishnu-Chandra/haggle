import { useEffect, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import api from "../services/api";
import { useCart } from "../context/CartContext";

export default function ProductDetails() {
  const { productId } = useParams();
  const navigate = useNavigate();
  const { addToCart, cartCount } = useCart();

  const [product, setProduct] = useState(null);
  const [activeBundle, setActiveBundle] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [addedNotice, setAddedNotice] = useState(false);
  const [productRecs, setProductRecs] = useState(null);

  useEffect(() => {
    async function fetchProduct() {
      try {
        setLoading(true);
        setError("");
        const [prodRes, recRes] = await Promise.all([
          api.get(`/products/${productId}`),
          api.get(`/products/${productId}/recommendations`).catch(() => ({ data: null })),
        ]);
        setProduct(prodRes.data);
        if (recRes.data) {
          setProductRecs(recRes.data);
        }

        // Check if there are active bundles for this merchant containing this product
        if (prodRes.data?.merchant_id) {
          try {
            const bundlesRes = await api.get(`/merchants/${prodRes.data.merchant_id}/bundles`);
            const matched = bundlesRes.data.find(
              (b) => b.active && b.products.some((p) => p.id === productId)
            );
            if (matched) {
              setActiveBundle(matched);
            }
          } catch (e) {
            console.error("Failed to load bundles:", e);
          }
        }
      } catch (err) {
        setError(err.response?.data?.detail || "Product not found");
      } finally {
        setLoading(false);
      }
    }
    if (productId) {
      fetchProduct();
    }
  }, [productId]);

  function handleAddToCart() {
    if (!product) return;
    addToCart(product, quantity);
    setAddedNotice(true);
    setTimeout(() => {
      setAddedNotice(false);
    }, 3500);
  }

  function handleHaggle() {
    if (!product) return;
    navigate(`/negotiate/${product.id}`);
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center font-sans">
        <p className="text-slate-400 text-lg">Loading product details...</p>
      </div>
    );
  }

  if (error || !product) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex flex-col items-center justify-center p-6 font-sans">
        <div className="bg-red-950/60 border border-red-800 text-red-300 rounded-2xl p-8 max-w-md text-center">
          <p className="text-lg font-semibold mb-4">{error || "Product not found"}</p>
          <button
            onClick={() => navigate("/")}
            className="bg-slate-800 hover:bg-slate-700 text-slate-200 px-5 py-2.5 rounded-xl font-medium transition"
          >
            ← Back to Products
          </button>
        </div>
      </div>
    );
  }

  const priceNum = parseFloat(product.price) || 0;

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
              Home
            </Link>

            <Link
              to="/cart"
              className="relative bg-slate-800 hover:bg-slate-700 text-slate-200 px-4 py-2 rounded-xl text-sm font-medium transition flex items-center gap-2 border border-slate-700"
            >
              <span>🛒 Cart</span>
              {cartCount > 0 && (
                <span className="bg-blue-600 text-white text-xs font-bold px-2 py-0.5 rounded-full">
                  {cartCount}
                </span>
              )}
            </Link>
          </div>
        </div>
      </header>

      {/* MAIN CONTENT */}
      <main className="max-w-5xl mx-auto px-6 py-10 flex-1 w-full">
        {/* Navigation Breadcrumb / Back button */}
        <div className="mb-6">
          <button
            onClick={() => navigate(-1)}
            className="text-slate-400 hover:text-blue-400 text-sm font-semibold flex items-center gap-1.5 transition"
          >
            ← Back
          </button>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-3xl p-8 lg:p-12 grid grid-cols-1 md:grid-cols-12 gap-10 shadow-2xl">
          {/* Left Column: Product Visual / Badges */}
          <div className="md:col-span-5 flex flex-col justify-between bg-slate-950/60 border border-slate-800 rounded-2xl p-8">
            <div>
              <div className="flex items-center justify-between mb-4">
                <span className="text-xs font-bold uppercase tracking-widest text-blue-400 bg-blue-950/80 border border-blue-800 px-3 py-1 rounded-full">
                  {product.category || "General"}
                </span>
                <span className="text-xs font-semibold text-emerald-400 bg-emerald-950/60 border border-emerald-800 px-2.5 py-1 rounded-full flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
                  In Stock
                </span>
              </div>

              <div className="h-48 flex items-center justify-center my-6 text-slate-600">
                <div className="text-center">
                  <div className="text-5xl mb-2">📦</div>
                  <p className="text-xs text-slate-500 font-medium">{product.brand || "Authentic Merchant Product"}</p>
                </div>
              </div>
            </div>

            <div className="border-t border-slate-800/80 pt-4 text-xs text-slate-400">
              <p>Merchant ID: <span className="font-mono text-slate-300">{product.merchant_id?.slice(0, 8)}...</span></p>
              <p className="mt-1">Product ID: <span className="font-mono text-slate-300">{product.id?.slice(0, 8)}...</span></p>
            </div>
          </div>

          {/* Right Column: Info & Actions */}
          <div className="md:col-span-7 flex flex-col justify-between">
            <div>
              {product.brand && (
                <p className="text-sm font-semibold uppercase tracking-wider text-slate-400 mb-1">
                  {product.brand}
                </p>
              )}

              <h1 className="text-3xl lg:text-4xl font-extrabold text-white tracking-tight mb-4">
                {product.name}
              </h1>

              {/* Price Banner */}
              <div className="bg-slate-950 border border-slate-800 rounded-2xl p-5 mb-6">
                <p className="text-xs text-slate-400 uppercase tracking-wider font-semibold mb-1">
                  Listed Catalog Price
                </p>
                <div className="flex items-baseline gap-3">
                  <span className="text-3xl lg:text-4xl font-black text-white">
                    ₹{priceNum.toFixed(2)}
                  </span>
                  <span className="text-xs text-slate-500">Inclusive of all taxes</span>
                </div>
              </div>

              {/* Description */}
              <div className="mb-6">
                <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300 mb-2">
                  Description
                </h3>
                <p className="text-slate-400 text-sm leading-relaxed">
                  {product.description || "High quality product from verified merchant catalog. Eligible for instant AI-native price and bundle negotiations."}
                </p>
              </div>

              {/* Active Bundle Promotion (Phase 10) */}
              {activeBundle && (
                <div className="mb-8 bg-gradient-to-r from-amber-950/40 via-slate-900 to-amber-950/20 border border-amber-800/80 rounded-2xl p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-extrabold uppercase tracking-wider text-amber-400 bg-amber-950 px-2.5 py-0.5 rounded-full border border-amber-800">
                      🎁 Available Store Bundle
                    </span>
                    <span className="text-xs font-bold text-emerald-400">
                      Save ₹{parseFloat(activeBundle.savings).toFixed(2)} ({parseFloat(activeBundle.discount_percent).toFixed(0)}% OFF)
                    </span>
                  </div>

                  <div>
                    <h4 className="text-sm font-bold text-white">{activeBundle.name}</h4>
                    <p className="text-xs text-slate-300 mt-1">
                      Includes: {activeBundle.products.map((p) => p.name).join(" + ")}
                    </p>
                  </div>

                  <div className="flex items-center justify-between pt-2 border-t border-amber-900/40">
                    <div>
                      <span className="text-xs text-slate-400 line-through mr-2">
                        ₹{parseFloat(activeBundle.original_price).toFixed(2)}
                      </span>
                      <span className="text-base font-black text-emerald-300">
                        ₹{parseFloat(activeBundle.bundle_price).toFixed(2)}
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={() => navigate(`/bundles/${activeBundle.id}`)}
                      className="bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold px-4 py-2 rounded-xl transition shadow"
                    >
                      View Bundle →
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Actions Section */}
            <div>
              {/* Quantity Selector */}
              <div className="flex items-center gap-4 mb-6">
                <span className="text-sm font-semibold text-slate-300">Quantity:</span>
                <div className="flex items-center bg-slate-950 border border-slate-800 rounded-xl overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setQuantity((q) => Math.max(1, q - 1))}
                    className="px-3.5 py-1.5 text-slate-300 hover:bg-slate-800 text-base font-bold transition"
                  >
                    -
                  </button>
                  <span className="px-4 py-1.5 font-bold text-white min-w-[2.5rem] text-center text-sm">
                    {quantity}
                  </span>
                  <button
                    type="button"
                    onClick={() => setQuantity((q) => q + 1)}
                    className="px-3.5 py-1.5 text-slate-300 hover:bg-slate-800 text-base font-bold transition"
                  >
                    +
                  </button>
                </div>
              </div>

              {/* Dual Action Buttons */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {/* 1. Normal Add to Cart */}
                <button
                  type="button"
                  onClick={handleAddToCart}
                  className="w-full bg-slate-800 hover:bg-slate-700 active:scale-[0.98] border border-slate-700 text-white font-bold py-3.5 px-6 rounded-xl transition flex items-center justify-center gap-2 shadow-lg"
                >
                  <span>🛒</span>
                  <span>Add to Cart</span>
                </button>

                {/* 2. AI Haggle / Negotiate */}
                <button
                  type="button"
                  onClick={handleHaggle}
                  className="w-full bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 active:scale-[0.98] text-white font-extrabold py-3.5 px-6 rounded-xl transition flex items-center justify-center gap-2 shadow-lg shadow-blue-900/30"
                >
                  <span>💬</span>
                  <span>Haggle Price</span>
                </button>
              </div>

              {/* Added to cart confirmation banner */}
              {addedNotice && (
                <div className="mt-4 bg-emerald-950/80 border border-emerald-700 text-emerald-300 px-4 py-3 rounded-xl text-sm flex items-center justify-between animate-fade-in">
                  <div className="flex items-center gap-2">
                    <span>✓</span>
                    <span>Added {quantity} unit{quantity > 1 ? "s" : ""} to cart!</span>
                  </div>
                  <Link
                    to="/cart"
                    className="text-emerald-200 font-bold underline hover:text-white transition text-xs"
                  >
                    View Cart →
                  </Link>
                </div>
              )}
              {/* Better Deal Banner (Phase 13) */}
              {productRecs?.better_deal && (
                <div className="mt-6 bg-gradient-to-r from-emerald-950/40 to-slate-950 border border-emerald-800/80 rounded-2xl p-4 flex items-center justify-between gap-4">
                  <div className="space-y-0.5">
                    <span className="text-[10px] font-black uppercase text-emerald-400 block tracking-wider">
                      💰 Better Value Deal
                    </span>
                    <h5 className="text-xs font-bold text-white">{productRecs.better_deal.title}</h5>
                    <p className="text-[11px] text-slate-300">{productRecs.better_deal.summary}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => navigate(`/bundles/${productRecs.better_deal.bundle_id}`)}
                    className="bg-emerald-600 hover:bg-emerald-500 text-slate-950 text-xs font-black px-4 py-2 rounded-xl transition shrink-0"
                  >
                    View Bundle →
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Phase 13: Frequently Bought Together & Similar Products */}
        {productRecs && (
          <div className="mt-12 space-y-10">
            {/* Frequently Bought Together */}
            {productRecs.frequently_bought_together?.length > 0 && (
              <div className="bg-slate-900/60 border border-slate-800 rounded-3xl p-6 sm:p-8 space-y-4">
                <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
                  <span className="text-xl">🔥</span>
                  <div>
                    <h3 className="text-lg font-bold text-white">Frequently Bought Together</h3>
                    <p className="text-xs text-slate-400">Shoppers frequently buy these companion items with {product.name}.</p>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4 pt-2">
                  {productRecs.frequently_bought_together.map((fbt) => (
                    <div
                      key={fbt.id}
                      className="bg-slate-950 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between space-y-3 hover:border-slate-700 transition"
                    >
                      <div className="space-y-1">
                        <span className="text-[10px] font-bold text-blue-400 uppercase">Companion Item</span>
                        <h4 className="text-sm font-bold text-white line-clamp-1">{fbt.title}</h4>
                        <p className="text-xs text-slate-400 line-clamp-2">{fbt.summary}</p>
                      </div>

                      <div className="flex items-center justify-between pt-2 border-t border-slate-800">
                        <span className="text-sm font-bold font-mono text-white">
                          ₹{parseFloat(fbt.metadata?.price || 0).toFixed(2)}
                        </span>
                        <Link
                          to={`/product/${fbt.product_id}`}
                          className="bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold px-3 py-1.5 rounded-xl transition"
                        >
                          View Item →
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Similar Products */}
            {productRecs.similar_products?.length > 0 && (
              <div className="bg-slate-900/60 border border-slate-800 rounded-3xl p-6 sm:p-8 space-y-4">
                <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
                  <span className="text-xl">✨</span>
                  <div>
                    <h3 className="text-lg font-bold text-white">You May Also Like</h3>
                    <p className="text-xs text-slate-400">Similar items in {product.category || "our catalog"}.</p>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4 pt-2">
                  {productRecs.similar_products.map((sim) => (
                    <Link
                      key={sim.id}
                      to={`/product/${sim.product_id}`}
                      className="bg-slate-950 border border-slate-800 hover:border-blue-600/60 rounded-2xl p-4 flex flex-col justify-between space-y-3 transition group"
                    >
                      <div className="space-y-1">
                        <span className="text-[10px] font-bold text-slate-500 uppercase">{sim.metadata?.category || "Product"}</span>
                        <h4 className="text-xs font-bold text-white group-hover:text-blue-300 transition line-clamp-2">{sim.title}</h4>
                      </div>

                      <div className="flex items-center justify-between pt-2 border-t border-slate-800">
                        <span className="text-xs font-bold font-mono text-emerald-400">
                          ₹{parseFloat(sim.metadata?.price || 0).toFixed(2)}
                        </span>
                        <span className="text-xs text-slate-400 group-hover:text-white transition">View →</span>
                      </div>
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
