import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api from "../services/api";
import Navbar from "../components/Navbar";
import { useAuth } from "../context/AuthContext";

export default function AdminDashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();

  // Commerces & Selection
  const [commerces, setCommerces] = useState([]);
  const [selectedCommerceId, setSelectedCommerceId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Data States
  const [overview, setOverview] = useState(null);
  const [merchantsPerformance, setMerchantsPerformance] = useState([]);
  const [commerceMerchants, setCommerceMerchants] = useState([]);
  const [bundles, setBundles] = useState([]);
  const [bundleOpps, setBundleOpps] = useState([]);
  const [growthActions, setGrowthActions] = useState([]);

  // Active Tab
  const [activeTab, setActiveTab] = useState("merchants"); // "merchants" | "provision" | "bundles" | "growth"

  // Provisioning Form State
  const [provMerchantId, setProvMerchantId] = useState("");
  const [provEmail, setProvEmail] = useState("");
  const [provPassword, setProvPassword] = useState("");
  const [provSubmitting, setProvSubmitting] = useState(false);
  const [provSuccess, setProvSuccess] = useState("");
  const [provError, setProvError] = useState("");

  // Currency helper
  const formatCurrency = (val, currency = "INR") => {
    const num = parseFloat(val || 0);
    const sym = currency === "INR" ? "₹" : "$";
    return `${sym}${num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  // 1. Initial Load: Commerces
  useEffect(() => {
    async function loadCommerces() {
      try {
        const res = await api.get("/commerce/");
        if (res.data && res.data.length > 0) {
          setCommerces(res.data);
          // If user has commerce_id, select it, else default to first
          const targetId = user?.commerce_id || res.data[0].id;
          setSelectedCommerceId(targetId);
        }
      } catch (err) {
        console.error("Failed to load commerces:", err);
        setError("Failed to load platform commerce entities.");
      }
    }
    loadCommerces();
  }, [user]);

  // 2. Fetch Commerce-Wide Analytics
  useEffect(() => {
    if (!selectedCommerceId) return;

    async function loadCommerceAnalytics() {
      setLoading(true);
      setError("");

      try {
        const [
          overviewRes,
          perfRes,
          merchantsRes,
          bundlesRes,
          bundleOppsRes,
          growthActionsRes,
        ] = await Promise.all([
          api.get(`/commerce/${selectedCommerceId}/command-center/overview`),
          api.get(`/commerce/${selectedCommerceId}/merchants/performance`),
          api.get(`/commerce/${selectedCommerceId}/merchants`),
          api.get(`/commerce/${selectedCommerceId}/bundles`),
          api.get(`/commerce/${selectedCommerceId}/bundle-opportunities`),
          api.get(`/commerce/${selectedCommerceId}/growth-actions`),
        ]);

        setOverview(overviewRes.data);
        setMerchantsPerformance(perfRes.data || []);
        setCommerceMerchants(merchantsRes.data || []);
        setBundles(bundlesRes.data || []);
        setBundleOpps(bundleOppsRes.data?.opportunities || []);
        setGrowthActions(growthActionsRes.data?.actions || []);

        if (merchantsRes.data && merchantsRes.data.length > 0 && !provMerchantId) {
          setProvMerchantId(merchantsRes.data[0].id);
        }
      } catch (err) {
        console.error("Failed to fetch commerce analytics:", err);
        setError("Error retrieving commerce analytics. Please check credentials or permissions.");
      } finally {
        setLoading(false);
      }
    }

    loadCommerceAnalytics();
  }, [selectedCommerceId]);

  // Provision Merchant User
  const handleProvisionMerchant = async (e) => {
    e.preventDefault();
    setProvSuccess("");
    setProvError("");

    if (!provMerchantId || !provEmail || !provPassword) {
      setProvError("Please select a merchant and provide both email and password.");
      return;
    }

    if (provPassword.length < 6) {
      setProvError("Password must be at least 6 characters long.");
      return;
    }

    setProvSubmitting(true);
    try {
      const res = await api.post("/auth/users", {
        email: provEmail.trim().toLowerCase(),
        password: provPassword,
        merchant_id: provMerchantId,
      });

      setProvSuccess(`Merchant user '${res.data.email}' successfully provisioned with role MERCHANT_USER.`);
      setProvEmail("");
      setProvPassword("");
    } catch (err) {
      setProvError(err.response?.data?.detail || err.message || "Failed to provision merchant account.");
    } finally {
      setProvSubmitting(false);
    }
  };

  const selectedCommerce = commerces.find((c) => c.id === selectedCommerceId);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
      <Navbar />

      {/* Admin Subheader */}
      <header className="bg-slate-900 border-b border-slate-800 px-6 py-4 sticky top-16 z-20">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-purple-600 to-indigo-600 flex items-center justify-center text-lg shadow-md shadow-purple-900/40">
              ⚡
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold text-white tracking-tight">Admin Command Center</h1>
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-purple-900/80 text-purple-300 border border-purple-700/60 uppercase tracking-wider">
                  Platform Admin
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Multi-Tenant Governance & Merchant Provisioning
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Commerce Selection */}
            {commerces.length > 1 ? (
              <div className="flex items-center gap-2">
                <label htmlFor="adm-commerce" className="text-xs text-slate-400 font-semibold">
                  Commerce:
                </label>
                <select
                  id="adm-commerce"
                  value={selectedCommerceId}
                  onChange={(e) => setSelectedCommerceId(e.target.value)}
                  className="bg-slate-800 border border-slate-700 text-slate-200 text-xs font-semibold rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-purple-500 transition"
                >
                  {commerces.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.merchant_count || 0} merchants)
                    </option>
                  ))}
                </select>
              </div>
            ) : selectedCommerce ? (
              <div className="flex items-center gap-1.5 bg-slate-800/80 border border-slate-700/80 px-3 py-1.5 rounded-xl text-xs">
                <span className="text-slate-400 font-semibold">Commerce:</span>
                <span className="text-white font-bold">{selectedCommerce.name}</span>
              </div>
            ) : null}

            <Link
              to="/merchant/dashboard"
              className="px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-xl text-xs font-bold transition flex items-center gap-1.5 shadow"
            >
              <span>🏪</span>
              <span>Merchant Hub</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-8 flex-1 w-full space-y-8">
        {error && (
          <div className="p-4 rounded-2xl bg-rose-950/80 border border-rose-800 text-rose-300 text-sm font-medium flex items-center gap-2">
            <span>⚠️</span>
            <span>{error}</span>
          </div>
        )}

        {/* Platform KPI Grid */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-400">Total Platform Revenue</span>
            <div className="text-2xl font-black text-white mt-1">
              {formatCurrency(overview?.revenue?.total_revenue || 0)}
            </div>
            <div className="text-xs text-slate-500 mt-1">Across all onboarded merchants</div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-400">Completed Orders</span>
            <div className="text-2xl font-black text-indigo-400 mt-1">
              {overview?.revenue?.completed_orders || 0}
            </div>
            <div className="text-xs text-slate-500 mt-1">
              Out of {overview?.revenue?.total_orders || 0} total initiated
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-400">Haggle AI Revenue</span>
            <div className="text-2xl font-black text-emerald-400 mt-1">
              {formatCurrency(overview?.negotiations?.negotiated_revenue || 0)}
            </div>
            <div className="text-xs text-emerald-500 font-semibold mt-1">
              {overview?.negotiations?.haggle_revenue_share || "0"}% of total platform sales
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-400">Managed Merchants</span>
            <div className="text-2xl font-black text-purple-400 mt-1">
              {commerceMerchants.length}
            </div>
            <div className="text-xs text-slate-500 mt-1">
              {bundles.length} active multi-product bundles
            </div>
          </div>
        </section>

        {/* Tab Navigation */}
        <div className="flex border-b border-slate-800 gap-6">
          <button
            onClick={() => setActiveTab("merchants")}
            className={`pb-3 text-sm font-bold transition border-b-2 flex items-center gap-2 ${
              activeTab === "merchants"
                ? "text-purple-400 border-purple-500"
                : "text-slate-400 border-transparent hover:text-slate-200"
            }`}
          >
            <span>📊</span>
            <span>Merchant Performance ({merchantsPerformance.length})</span>
          </button>
          <button
            onClick={() => setActiveTab("provision")}
            className={`pb-3 text-sm font-bold transition border-b-2 flex items-center gap-2 ${
              activeTab === "provision"
                ? "text-purple-400 border-purple-500"
                : "text-slate-400 border-transparent hover:text-slate-200"
            }`}
          >
            <span>👤</span>
            <span>Provision Merchant Accounts</span>
          </button>
          <button
            onClick={() => setActiveTab("bundles")}
            className={`pb-3 text-sm font-bold transition border-b-2 flex items-center gap-2 ${
              activeTab === "bundles"
                ? "text-purple-400 border-purple-500"
                : "text-slate-400 border-transparent hover:text-slate-200"
            }`}
          >
            <span>📦</span>
            <span>Platform Bundles ({bundles.length})</span>
          </button>
          <button
            onClick={() => setActiveTab("growth")}
            className={`pb-3 text-sm font-bold transition border-b-2 flex items-center gap-2 ${
              activeTab === "growth"
                ? "text-purple-400 border-purple-500"
                : "text-slate-400 border-transparent hover:text-slate-200"
            }`}
          >
            <span>🚀</span>
            <span>Growth Actions ({growthActions.length})</span>
          </button>
        </div>

        {/* Tab 1: Merchant Leaderboard */}
        {activeTab === "merchants" && (
          <section className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
            <h2 className="text-lg font-bold text-white">Merchant Performance Leaderboard</h2>
            <p className="text-xs text-slate-400">
              Authoritative financial overview and operational health across all stores within this commerce.
            </p>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-xs font-bold text-slate-400 uppercase tracking-wider">
                    <th className="py-3 px-4">Merchant Store</th>
                    <th className="py-3 px-4">Revenue</th>
                    <th className="py-3 px-4">Completed Orders</th>
                    <th className="py-3 px-4">Profit</th>
                    <th className="py-3 px-4">Low Stock</th>
                    <th className="py-3 px-4">Negotiations</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {merchantsPerformance.map((m) => (
                    <tr key={m.merchant_id} className="hover:bg-slate-800/40 transition">
                      <td className="py-3.5 px-4 font-bold text-white">
                        {m.name}
                        <span className="block text-[10px] text-slate-500 font-normal">{m.merchant_id}</span>
                      </td>
                      <td className="py-3.5 px-4 font-semibold text-emerald-400">
                        {formatCurrency(m.revenue, m.currency)}
                      </td>
                      <td className="py-3.5 px-4 text-slate-300 font-medium">
                        {m.completed_orders} / {m.total_orders}
                      </td>
                      <td className="py-3.5 px-4 text-slate-300 font-medium">
                        {formatCurrency(m.profit, m.currency)}
                      </td>
                      <td className="py-3.5 px-4">
                        {m.low_stock_count > 0 ? (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-950 text-amber-400 border border-amber-800">
                            {m.low_stock_count} items
                          </span>
                        ) : (
                          <span className="text-xs text-slate-500">Normal</span>
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-slate-300">
                        {m.negotiation_count} sessions
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <Link
                          to={`/merchant/dashboard`}
                          className="px-3 py-1 bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white rounded-lg text-xs font-semibold transition border border-slate-700"
                        >
                          View Hub
                        </Link>
                      </td>
                    </tr>
                  ))}
                  {merchantsPerformance.length === 0 && (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-slate-500 text-xs">
                        No active merchants configured for this commerce.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* Tab 2: Provision Merchant User Accounts */}
        {activeTab === "provision" && (
          <section className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl max-w-2xl space-y-6">
            <div>
              <h2 className="text-lg font-bold text-white flex items-center gap-2">
                <span>🔐</span>
                <span>Provision Merchant User Account</span>
              </h2>
              <p className="text-xs text-slate-400 mt-1">
                Commerce Admins exclusively hold permission to create merchant accounts assigned strictly to stores within this commerce.
              </p>
            </div>

            {provSuccess && (
              <div className="p-4 rounded-xl bg-emerald-950/80 border border-emerald-800 text-emerald-300 text-xs font-semibold flex items-center gap-2">
                <span>✅</span>
                <span>{provSuccess}</span>
              </div>
            )}

            {provError && (
              <div className="p-4 rounded-xl bg-rose-950/80 border border-rose-800 text-rose-300 text-xs font-semibold flex items-center gap-2">
                <span>⚠️</span>
                <span>{provError}</span>
              </div>
            )}

            <form onSubmit={handleProvisionMerchant} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-300 mb-1.5">
                  Assign To Merchant Store
                </label>
                <select
                  value={provMerchantId}
                  onChange={(e) => setProvMerchantId(e.target.value)}
                  required
                  className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-sm text-slate-100 focus:outline-none focus:border-purple-500 transition"
                >
                  <option value="" disabled>Select Merchant Store</option>
                  {commerceMerchants.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.currency})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-300 mb-1.5">
                  Merchant User Email
                </label>
                <input
                  type="email"
                  value={provEmail}
                  onChange={(e) => setProvEmail(e.target.value)}
                  placeholder="merchant.staff@store.com"
                  required
                  className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-purple-500 transition"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-300 mb-1.5">
                  Temporary Password
                </label>
                <input
                  type="password"
                  value={provPassword}
                  onChange={(e) => setProvPassword(e.target.value)}
                  placeholder="••••••••"
                  minLength={6}
                  required
                  className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-purple-500 transition"
                />
              </div>

              <button
                type="submit"
                disabled={provSubmitting}
                className="w-full py-3 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white rounded-xl text-sm font-bold shadow-lg transition disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {provSubmitting ? (
                  <>
                    <span className="inline-block animate-spin">🔄</span>
                    <span>Provisioning Merchant Account...</span>
                  </>
                ) : (
                  "Create Merchant User"
                )}
              </button>
            </form>
          </section>
        )}

        {/* Tab 3: Platform Bundles */}
        {activeTab === "bundles" && (
          <section className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-6">
            <div>
              <h2 className="text-lg font-bold text-white">Platform Bundles & Opportunities</h2>
              <p className="text-xs text-slate-400 mt-1">
                Overview of multi-product deals across merchants in this commerce.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {bundles.map((b) => (
                <div key={b.id} className="p-4 bg-slate-950/80 border border-slate-800 rounded-2xl flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-bold text-white">{b.name}</h3>
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-950 text-emerald-400 border border-emerald-800">
                        {b.active ? "ACTIVE" : "INACTIVE"}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-2">
                      Price: <span className="text-white font-semibold">{formatCurrency(b.bundle_price)}</span> (Base: {formatCurrency(b.original_total_price)})
                    </p>
                    <p className="text-xs text-emerald-400 mt-0.5">
                      Savings: {formatCurrency(b.savings_amount)} ({b.discount_percent}% off)
                    </p>
                  </div>
                  <div className="mt-4 pt-3 border-t border-slate-800 text-[11px] text-slate-500">
                    Includes {b.items?.length || 0} product(s)
                  </div>
                </div>
              ))}
              {bundles.length === 0 && (
                <p className="text-xs text-slate-500 py-6">No platform bundles configured yet.</p>
              )}
            </div>
          </section>
        )}

        {/* Tab 4: Growth Actions */}
        {activeTab === "growth" && (
          <section className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
            <h2 className="text-lg font-bold text-white">Commerce-Wide Growth Opportunities</h2>
            <div className="space-y-3">
              {growthActions.map((a, idx) => (
                <div key={idx} className="p-4 bg-slate-950 border border-slate-800 rounded-2xl flex items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-white">{a.title}</span>
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-950 text-indigo-300 border border-indigo-800">
                        {a.merchant_name || a.merchant_id}
                      </span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        a.priority === "HIGH"
                          ? "bg-rose-950 text-rose-300 border border-rose-800"
                          : "bg-slate-800 text-slate-300"
                      }`}>
                        {a.priority}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">{a.summary || a.reason}</p>
                  </div>
                </div>
              ))}
              {growthActions.length === 0 && (
                <p className="text-xs text-slate-500 py-6">No outstanding growth actions found.</p>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
