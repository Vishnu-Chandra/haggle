import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import ProductCard from "../components/ProductCard";
import { useCart } from "../context/CartContext";

export default function Home() {
  const [products, setProducts] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [selectedWhyThis, setSelectedWhyThis] = useState(null);
  const [recFilter, setRecFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const { cartCount } = useCart();

  const customerId = localStorage.getItem("haggle_customer_id") || localStorage.getItem("haggle_session_id") || "guest_customer";

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [prodRes, recRes] = await Promise.all([
          api.get("/products/"),
          api.get(`/customers/${customerId}/recommendations?limit=8`),
        ]);
        setProducts(prodRes.data);
        if (recRes.data && recRes.data.recommendations) {
          setRecommendations(recRes.data.recommendations);
        }
      } catch (err) {
        console.error(err);
        setError("Unable to load products. Is the backend running?");
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [customerId]);

  const filteredRecs = recommendations.filter((r) => {
    if (recFilter === "ALL") return true;
    if (recFilter === "BUNDLES") return r.type === "BUNDLE_RECOMMENDATION";
    if (recFilter === "HAGGLE") return r.type === "HAGGLE_OPPORTUNITY";
    if (recFilter === "PRODUCTS") return r.type === "PRODUCT_RECOMMENDATION" || r.type === "FREQUENTLY_BOUGHT_TOGETHER";
    return true;
  });

  return (
    <div className="min-h-screen bg-slate-950 text-white font-sans flex flex-col">
      {/* Top Navbar */}
      <header className="bg-slate-900 border-b border-slate-800 sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <Link
            to="/"
            className="text-xl font-extrabold text-blue-400 tracking-wider hover:text-blue-300 transition"
          >
            HAGGLE
          </Link>

          <div className="flex items-center gap-3">
            <Link
              to="/savings"
              className="text-xs font-bold text-emerald-400 bg-emerald-950/70 hover:bg-emerald-900 border border-emerald-800/80 px-3.5 py-2 rounded-xl transition flex items-center gap-1.5 shadow"
            >
              <span>💰</span>
              <span>My Savings</span>
            </Link>

            <Link
              to="/merchant/dashboard"
              className="text-xs font-semibold text-slate-300 hover:text-white bg-slate-800/80 hover:bg-slate-700 px-3.5 py-2 rounded-xl border border-slate-700 transition flex items-center gap-1.5"
            >
              <span>📊</span>
              <span>Merchant Growth</span>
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

      {/* Hero */}
      <section className="max-w-6xl mx-auto px-6 pt-14 pb-10">
        <div className="max-w-3xl">
          <p className="text-blue-400 font-semibold mb-3 tracking-wider text-xs uppercase">
            AI-NATIVE COMMERCE
          </p>

          <h1 className="text-4xl sm:text-5xl font-black tracking-tight text-white">
            Don't just buy.
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-blue-400 to-indigo-400">
              {" "}Haggle.
            </span>
          </h1>

          <p className="text-slate-400 text-base sm:text-lg mt-4 leading-relaxed">
            Discover products, view details, buy directly at listed catalog price,
            or let AI agents negotiate personalized prices and bundles in real-time.
          </p>
        </div>
      </section>

      {/* Phase 13: Recommended For You Section */}
      {recommendations.length > 0 && (
        <section className="max-w-6xl mx-auto px-6 pb-12 w-full">
          <div className="bg-gradient-to-br from-blue-950/40 via-slate-900 to-indigo-950/40 border border-blue-800/40 rounded-3xl p-6 sm:p-8 space-y-6 shadow-xl">
            <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-800 pb-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-xl">✨</span>
                  <h2 className="text-2xl font-black text-white tracking-tight">Recommended For You</h2>
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Personalized discovery powered by purchase affinity, co-purchase intelligence, and active deals.
                </p>
              </div>

              {/* Filter Tabs */}
              <div className="flex items-center gap-1.5 bg-slate-950/80 border border-slate-800 p-1 rounded-2xl self-stretch sm:self-auto overflow-x-auto">
                {["ALL", "PRODUCTS", "BUNDLES", "HAGGLE"].map((tab) => (
                  <button
                    key={tab}
                    onClick={() => setRecFilter(tab)}
                    className={`text-[11px] font-bold px-3 py-1.5 rounded-xl transition uppercase ${
                      recFilter === tab
                        ? "bg-blue-600 text-white shadow"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    {tab}
                  </button>
                ))}
              </div>
            </div>

            {/* Recommendations Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {filteredRecs.map((rec) => (
                <div
                  key={rec.id}
                  className="bg-slate-950/90 border border-slate-800 hover:border-blue-600/60 transition-all duration-200 rounded-2xl p-4 flex flex-col justify-between space-y-4 group shadow-md"
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <span className={`text-[10px] font-black uppercase px-2 py-0.5 rounded-full border ${
                        rec.type === "BUNDLE_RECOMMENDATION"
                          ? "bg-purple-950 text-purple-400 border-purple-800"
                          : rec.type === "HAGGLE_OPPORTUNITY"
                          ? "bg-emerald-950 text-emerald-400 border-emerald-800"
                          : "bg-blue-950 text-blue-400 border-blue-800"
                      }`}>
                        {rec.type === "BUNDLE_RECOMMENDATION"
                          ? "🎁 Bundle Deal"
                          : rec.type === "HAGGLE_OPPORTUNITY"
                          ? "💬 Negotiable"
                          : "🔥 Top Pick"}
                      </span>

                      <button
                        type="button"
                        onClick={() => setSelectedWhyThis(rec)}
                        className="text-[10px] text-slate-500 hover:text-blue-400 font-semibold transition"
                      >
                        Why this? ℹ️
                      </button>
                    </div>

                    <h3 className="text-sm font-bold text-white group-hover:text-blue-300 transition line-clamp-2">
                      {rec.title}
                    </h3>
                    <p className="text-xs text-slate-400 line-clamp-2 leading-relaxed">
                      {rec.summary}
                    </p>
                  </div>

                  <div className="space-y-3 pt-2 border-t border-slate-800/80">
                    <div className="flex items-center justify-between">
                      {rec.metadata?.bundle_price ? (
                        <div>
                          <span className="text-[10px] text-slate-500 block">Bundle Price</span>
                          <span className="text-sm font-bold font-mono text-emerald-400">
                            ₹{parseFloat(rec.metadata.bundle_price).toFixed(2)}
                          </span>
                        </div>
                      ) : rec.metadata?.price ? (
                        <div>
                          <span className="text-[10px] text-slate-500 block">Price</span>
                          <span className="text-sm font-bold font-mono text-white">
                            ₹{parseFloat(rec.metadata.price).toFixed(2)}
                          </span>
                        </div>
                      ) : null}

                      {rec.metadata?.savings && parseFloat(rec.metadata.savings) > 0 && (
                        <span className="text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-800 px-2 py-0.5 rounded-lg">
                          Save ₹{parseFloat(rec.metadata.savings).toFixed(0)}
                        </span>
                      )}
                    </div>

                    {rec.bundle_id ? (
                      <Link
                        to={`/bundles/${rec.bundle_id}`}
                        className="w-full bg-purple-600 hover:bg-purple-500 text-white text-xs font-bold py-2 rounded-xl transition text-center block"
                      >
                        View Bundle →
                      </Link>
                    ) : (
                      <div className="flex gap-2">
                        <Link
                          to={`/product/${rec.product_id}`}
                          className="flex-1 bg-slate-800 hover:bg-slate-700 text-white text-xs font-bold py-2 rounded-xl transition text-center block"
                        >
                          View
                        </Link>
                        {rec.type === "HAGGLE_OPPORTUNITY" && (
                          <Link
                            to={`/product/${rec.product_id}`}
                            className="flex-1 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-slate-950 text-xs font-black py-2 rounded-xl transition text-center block"
                          >
                            Haggle 💬
                          </Link>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Why This Explanation Modal */}
      {selectedWhyThis && (
        <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-3xl max-w-md w-full p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <span className="text-xl">💡</span>
                <h3 className="text-sm font-bold text-white">Why was this recommended?</h3>
              </div>
              <button
                onClick={() => setSelectedWhyThis(null)}
                className="text-slate-400 hover:text-white text-sm font-bold"
              >
                ✕
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div className="bg-slate-950 rounded-xl p-3 border border-slate-800">
                <span className="text-[10px] text-blue-400 font-bold uppercase block mb-1">Item Title</span>
                <span className="text-white font-semibold">{selectedWhyThis.title}</span>
              </div>

              <div className="bg-gradient-to-br from-blue-950/40 to-slate-950 border border-blue-800/40 rounded-xl p-4 space-y-1.5">
                <span className="text-[10px] text-emerald-400 font-bold uppercase block">AI Strategic Commentary</span>
                <p className="text-slate-200 text-xs leading-relaxed">
                  {selectedWhyThis.explanation || selectedWhyThis.summary}
                </p>
              </div>

              <div className="text-[11px] text-slate-400 leading-relaxed bg-slate-950 p-3 rounded-xl border border-slate-800">
                <span>Reason Code: </span>
                <span className="text-blue-400 font-mono font-semibold">{selectedWhyThis.reason_code}</span>
              </div>
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setSelectedWhyThis(null)}
                className="bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold px-4 py-2 rounded-xl transition"
              >
                Got It
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Products Grid */}
      <section className="max-w-6xl mx-auto px-6 pb-20 flex-1 w-full">
        <div className="flex items-center justify-between mb-8 border-b border-slate-800 pb-4">
          <div>
            <h2 className="text-2xl font-extrabold text-white">
              Catalog Products
            </h2>
            <p className="text-slate-400 text-sm mt-1">
              Choose a product to view details, buy, or start an AI price negotiation.
            </p>
          </div>

          <span className="text-xs font-bold uppercase tracking-wider text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1.5 rounded-full">
            {products.length} Products
          </span>
        </div>

        {loading && (
          <div className="text-slate-400 text-center py-12">
            Loading products...
          </div>
        )}

        {error && (
          <div className="bg-red-950/60 border border-red-800 text-red-300 rounded-2xl p-6 text-center max-w-lg mx-auto">
            {error}
          </div>
        )}

        {!loading && !error && products.length === 0 && (
          <div className="text-slate-400 text-center py-12">
            No products available.
          </div>
        )}

        {!loading && !error && products.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {products.map((product) => (
              <ProductCard
                key={product.id}
                product={product}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
