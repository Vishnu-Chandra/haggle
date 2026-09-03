import { useEffect, useState } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../context/AuthContext";

export default function MerchantDashboard() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuth();
  const isAdminRoute = location.pathname.startsWith("/admin") || user?.role === "COMMERCE_ADMIN";

  // Commerce & Merchant Selection State
  const [commerces, setCommerces] = useState([]);
  const [selectedCommerceId, setSelectedCommerceId] = useState("");
  const [merchants, setMerchants] = useState([]);
  const [selectedMerchantId, setSelectedMerchantId] = useState(""); // "" = All Merchants

  // Dashboard Data State
  const [overview, setOverview] = useState(null);
  const [products, setProducts] = useState([]);
  const [orders, setOrders] = useState([]);
  const [negotiationsData, setNegotiationsData] = useState(null);
  const [inventoryData, setInventoryData] = useState(null);
  const [bundleOppsData, setBundleOppsData] = useState(null);
  const [insightsData, setInsightsData] = useState(null);
  const [bundlesList, setBundlesList] = useState([]);
  const [merchantActions, setMerchantActions] = useState([]);
  const [growthActions, setGrowthActions] = useState([]);
  const [merchantPerformance, setMerchantPerformance] = useState([]);

  const [selectedGrowthAction, setSelectedGrowthAction] = useState(null);
  const [growthActionFilter, setGrowthActionFilter] = useState("ALL");
  const [executingActionId, setExecutingActionId] = useState(null);
  const [growthSuccessMsg, setGrowthSuccessMsg] = useState("");

  // Modal State for Bundle Creation
  const [createBundleModal, setCreateBundleModal] = useState(null);
  const [bundleNameInput, setBundleNameInput] = useState("");
  const [creatingBundle, setCreatingBundle] = useState(false);
  const [bundleSuccessMsg, setBundleSuccessMsg] = useState("");

  const [activeTab, setActiveTab] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const isAllMerchants = !selectedMerchantId;

  // Currency helper
  const formatCurrency = (val, currency = "INR") => {
    const num = parseFloat(val || 0);
    const sym = currency === "INR" ? "₹" : "$";
    return `${sym}${num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  // --------------------------------------------------
  // 1. Initial Load: Fetch Commerces List
  // --------------------------------------------------
  useEffect(() => {
    async function loadCommerces() {
      try {
        const res = await api.get("/commerce/");
        if (res.data && res.data.length > 0) {
          setCommerces(res.data);
          setSelectedCommerceId(res.data[0].id);
        } else {
          // Fallback: If no commerce endpoint exists, fetch merchants directly
          const mRes = await api.get("/merchants/");
          if (mRes.data && mRes.data.length > 0) {
            setMerchants(mRes.data);
            setSelectedMerchantId(mRes.data[0].id);
          }
        }
      } catch (err) {
        console.error("Failed to load commerces:", err);
        // Fallback to merchants
        try {
          const mRes = await api.get("/merchants/");
          if (mRes.data && mRes.data.length > 0) {
            setMerchants(mRes.data);
            setSelectedMerchantId(mRes.data[0].id);
          }
        } catch (e) {
          setError("Failed to initialize Command Center. Please verify backend connection.");
        }
      }
    }
    loadCommerces();
  }, []);

  // --------------------------------------------------
  // 2. When selectedCommerceId changes, fetch its merchants
  // --------------------------------------------------
  useEffect(() => {
    if (!selectedCommerceId) return;

    async function loadCommerceMerchants() {
      try {
        const res = await api.get(`/commerce/${selectedCommerceId}/merchants`);
        setMerchants(res.data || []);
        // Reset to "All Merchants" view by default
        setSelectedMerchantId("");
      } catch (err) {
        console.error("Failed to load commerce merchants:", err);
      }
    }
    loadCommerceMerchants();
  }, [selectedCommerceId]);

  // --------------------------------------------------
  // 3. Fetch Analytics when Commerce or Merchant changes
  // --------------------------------------------------
  const fetchAnalytics = async () => {
    if (!selectedCommerceId && !selectedMerchantId) return;
    setLoading(true);
    setError("");

    try {
      if (isAllMerchants) {
        // ==========================================
        // A. COMMERCE COMMAND CENTER (ALL MERCHANTS)
        // ==========================================
        const [
          overviewRes,
          inventoryRes,
          negotiationsRes,
          bundlesRes,
          bundleOppsRes,
          growthActionsRes,
          perfRes,
        ] = await Promise.all([
          api.get(`/commerce/${selectedCommerceId}/command-center/overview`),
          api.get(`/commerce/${selectedCommerceId}/analytics/inventory`),
          api.get(`/commerce/${selectedCommerceId}/analytics/negotiations`),
          api.get(`/commerce/${selectedCommerceId}/bundles`),
          api.get(`/commerce/${selectedCommerceId}/bundle-opportunities`),
          api.get(`/commerce/${selectedCommerceId}/growth-actions`),
          api.get(`/commerce/${selectedCommerceId}/merchants/performance`),
        ]);

        const ov = overviewRes.data;
        setOverview({
          total_revenue: ov.revenue?.total_revenue || 0,
          total_orders: ov.revenue?.total_orders || 0,
          completed_orders: ov.revenue?.completed_orders || 0,
          pending_orders: ov.revenue?.pending_orders || 0,
          total_profit: ov.revenue?.total_profit || 0,
          average_order_value: ov.revenue?.average_order_value || 0,
          merchant_count: ov.merchant_count || 0,
          product_count: ov.product_count || 0,
          commerce_name: ov.commerce_name,
          currency: ov.currency || "INR",
        });

        const inv = inventoryRes.data;
        setInventoryData({
          analysis_period_days: 30,
          summary: {
            total_products: inv.products_monitored || 0,
            total_units: inv.total_units_in_stock || 0,
            reserved_units: inv.reserved_units || 0,
            available_units: inv.available_units || 0,
            low_stock_products: inv.low_stock_count || 0,
            out_of_stock_products: inv.out_of_stock_count || 0,
            overstocked_products: inv.overstocked_count || 0,
          },
          merchants_breakdown: inv.merchants || [],
          products: inv.products || [],
        });

        const neg = negotiationsRes.data;
        setNegotiationsData({
          funnel: {
            total: neg.total_sessions || 0,
            accepted: neg.accepted_sessions || 0,
            negotiation_to_order_rate: neg.negotiation_to_sale_rate || 0,
            acceptance_rate: neg.negotiation_acceptance_rate || 0,
          },
          revenue: {
            negotiated_revenue: neg.negotiated_revenue || 0,
            negotiated_orders: neg.completed_negotiated_orders || 0,
            negotiated_profit: neg.negotiated_profit || 0,
            haggle_revenue_share: neg.haggle_revenue_share || 0,
          },
        });

        setBundlesList(bundlesRes.data || []);
        setBundleOppsData(bundleOppsRes.data || { total_opportunities: 0, opportunities: [] });
        setGrowthActions(growthActionsRes.data?.actions || []);
        setMerchantPerformance(perfRes.data || []);
        setMerchantActions([]);

        // Build synthetic guidance for Commerce
        setInsightsData({
          source: "COMMERCE_AGGREGATED",
          insights: (growthActionsRes.data?.actions || []).slice(0, 3).map((a) => ({
            title: a.title,
            description: a.summary,
            priority: a.priority,
            type: a.type,
            action: a.type === "BUNDLE_RECOMMENDATION" ? "CREATE_BUNDLE" : "VIEW_ANALYTICS",
            product_ids: a.product_ids || [],
          })),
        });
      } else {
        // ==========================================
        // B. SPECIFIC MERCHANT DRILL-DOWN
        // ==========================================
        const [
          overviewRes,
          productsRes,
          ordersRes,
          negotiationsRes,
          inventoryRes,
          bundleOppsRes,
          insightsRes,
          bundlesRes,
          actionsRes,
          growthActionsRes,
        ] = await Promise.all([
          api.get(`/merchants/${selectedMerchantId}/analytics/overview`),
          api.get(`/merchants/${selectedMerchantId}/analytics/products`),
          api.get(`/merchants/${selectedMerchantId}/analytics/orders`),
          api.get(`/merchants/${selectedMerchantId}/analytics/negotiations`),
          api.get(`/merchants/${selectedMerchantId}/analytics/inventory`),
          api.get(`/merchants/${selectedMerchantId}/analytics/bundle-opportunities`),
          api.get(`/merchants/${selectedMerchantId}/insights`),
          api.get(`/merchants/${selectedMerchantId}/bundles`),
          api.get(`/merchants/${selectedMerchantId}/actions`),
          api.get(`/merchants/${selectedMerchantId}/growth-actions`),
        ]);

        setOverview(overviewRes.data);
        setProducts(productsRes.data || []);
        setOrders(ordersRes.data || []);
        setNegotiationsData(negotiationsRes.data);
        setInventoryData(inventoryRes.data);
        setBundleOppsData(bundleOppsRes.data);
        setInsightsData(insightsRes.data);
        setBundlesList(bundlesRes.data || []);
        setMerchantActions(actionsRes.data || []);
        setGrowthActions(growthActionsRes.data?.actions || []);
        setMerchantPerformance([]);
      }
    } catch (err) {
      console.error(err);
      setError(err.response?.data?.detail || "Failed to fetch analytics. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAnalytics();
  }, [selectedCommerceId, selectedMerchantId]);

  // --------------------------------------------------
  // 4. Handle Bundle Activation / Deactivation
  // --------------------------------------------------
  const handleToggleBundleActive = async (bundleId, currentActive, merchantId = null) => {
    const targetMId = merchantId || selectedMerchantId || (merchants[0] && merchants[0].id);
    if (!targetMId) return;

    try {
      const res = await api.patch(`/merchants/${targetMId}/bundles/${bundleId}`, {
        active: !currentActive,
      });
      setBundlesList((prev) =>
        prev.map((b) => (b.bundle_id === bundleId || b.id === bundleId ? { ...b, active: !currentActive } : b))
      );
      fetchAnalytics();
    } catch (err) {
      alert(err.response?.data?.detail || "Failed to update bundle status.");
    }
  };

  // --------------------------------------------------
  // 5. Open Modal for Bundle Opportunity
  // --------------------------------------------------
  const openCreateModalForOpp = (opp) => {
    setCreateBundleModal({
      product_ids: [opp.product_a.id, opp.product_b.id],
      product_a: opp.product_a,
      product_b: opp.product_b,
      original_total: opp.original_total,
      suggested_bundle_price: opp.suggested_bundle_price,
      discount_percent: opp.discount_percent,
      savings: opp.savings,
      margin_percent: opp.margin_percent,
      merchant_id: opp.merchant_id || selectedMerchantId,
    });
    setBundleNameInput(`${opp.product_a.name} + ${opp.product_b.name} Deal`);
  };

  // --------------------------------------------------
  // 6. Submit Bundle Creation
  // --------------------------------------------------
  const handleConfirmCreateBundle = async () => {
    if (!createBundleModal || !bundleNameInput.trim()) return;
    setCreatingBundle(true);
    const targetMId = createBundleModal.merchant_id || selectedMerchantId || (merchants[0] && merchants[0].id);

    try {
      await api.post(`/merchants/${targetMId}/bundles`, {
        name: bundleNameInput.trim(),
        product_ids: createBundleModal.product_ids,
      });

      setBundleSuccessMsg(`Successfully created and activated "${bundleNameInput.trim()}"!`);
      setTimeout(() => setBundleSuccessMsg(""), 4000);
      setCreateBundleModal(null);
      fetchAnalytics();
    } catch (err) {
      alert(err.response?.data?.detail || "Failed to create bundle. Please check inventory or policy.");
    } finally {
      setCreatingBundle(false);
    }
  };

  // --------------------------------------------------
  // 7. Handle Smart Action from Insight Card
  // --------------------------------------------------
  const handleInsightAction = (insight) => {
    if (insight.action === "CREATE_BUNDLE") {
      if (insight.product_ids && insight.product_ids.length >= 2) {
        const matchingOpp = bundleOppsData?.opportunities?.find(
          (o) =>
            insight.product_ids.includes(o.product_a.id) &&
            insight.product_ids.includes(o.product_b.id)
        );
        if (matchingOpp) {
          openCreateModalForOpp(matchingOpp);
          return;
        }
      }
      setActiveTab("growth_opps");
    } else if (insight.action === "VIEW_PRODUCT") {
      if (insight.product_ids && insight.product_ids.length > 0) {
        navigate(`/product/${insight.product_ids[0]}`);
      }
    } else if (insight.action === "VIEW_INVENTORY") {
      setActiveTab("inventory");
    } else if (insight.action === "VIEW_ANALYTICS") {
      setActiveTab("growth");
    }
  };

  // --------------------------------------------------
  // 8. Handle Growth Action Status Transition
  // --------------------------------------------------
  const handleStatusTransition = async (action, newStatus) => {
    const targetMId = action.merchant_id || selectedMerchantId;
    if (!targetMId) return;

    try {
      const res = await api.patch(`/merchants/${targetMId}/growth-actions/${action.id}`, {
        status: newStatus,
      });
      setGrowthActions((prev) =>
        prev.map((a) => (a.id === action.id ? { ...a, status: newStatus } : a))
      );
      if (selectedGrowthAction && selectedGrowthAction.id === action.id) {
        setSelectedGrowthAction({ ...selectedGrowthAction, status: newStatus });
      }
    } catch (err) {
      alert(err.response?.data?.detail || "Failed to update action status.");
    }
  };

  // --------------------------------------------------
  // 9. Handle Authoritative Growth Action Execution
  // --------------------------------------------------
  const handleExecuteGrowthAction = async (action, customName = null) => {
    if (!action) return;
    const targetMId = action.merchant_id || selectedMerchantId;
    if (!targetMId) {
      alert("Missing merchant context for this growth action.");
      return;
    }

    setExecutingActionId(action.id);
    try {
      const res = await api.post(
        `/merchants/${targetMId}/growth-actions/${action.id}/execute`,
        {
          confirm: true,
          custom_name: customName,
        }
      );

      setGrowthSuccessMsg(res.data.message || "Growth Action executed successfully!");
      setTimeout(() => setGrowthSuccessMsg(""), 5000);
      setSelectedGrowthAction(null);
      fetchAnalytics();
    } catch (err) {
      alert(err.response?.data?.detail || "Failed to execute growth action.");
    } finally {
      setExecutingActionId(null);
    }
  };

  const selectedCommerce = commerces.find((c) => c.id === selectedCommerceId);
  const selectedMerchant = merchants.find((m) => m.id === selectedMerchantId);
  const activeCurrency = overview?.currency || selectedMerchant?.currency || "INR";

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
      {/* Top Navbar */}
      <header className="bg-slate-900/90 backdrop-blur border-b border-slate-800 sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between gap-4">
          {/* Brand & Mode */}
          <div className="flex items-center gap-3 shrink-0">
            <Link
              to="/admin"
              className="text-xl font-black bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent tracking-wider hover:opacity-90 transition"
            >
              HAGGLE
            </Link>
            <span className="text-slate-700">|</span>
            <span className="text-xs font-bold text-slate-300 flex items-center gap-1.5 bg-slate-800/80 px-2.5 py-1 rounded-full border border-slate-700/60">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
              <span>{isAllMerchants ? "Commerce Command Center" : "Merchant Command Center"}</span>
            </span>
          </div>

          {/* Center: Scope Controls */}
          <div className="hidden lg:flex items-center gap-3">
            {/* 1. Commerce Indicator / Switcher */}
            {commerces.length > 1 ? (
              <div className="flex items-center gap-1.5 bg-slate-800/80 border border-slate-700 px-3 py-1 rounded-xl text-xs">
                <span className="text-slate-400 font-semibold">Commerce:</span>
                <select
                  id="commerce-select"
                  value={selectedCommerceId}
                  onChange={(e) => setSelectedCommerceId(e.target.value)}
                  className="bg-transparent text-white font-bold focus:outline-none cursor-pointer"
                >
                  {commerces.map((c) => (
                    <option key={c.id} value={c.id} className="bg-slate-900 text-white">
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
            ) : selectedCommerce ? (
              <div className="flex items-center gap-1.5 bg-slate-800/80 border border-slate-700/80 px-3 py-1 rounded-xl text-xs">
                <span className="text-slate-400 font-semibold">Commerce:</span>
                <span className="text-white font-bold">{selectedCommerce.name}</span>
              </div>
            ) : null}

            {/* 2. View Switcher (All Merchants vs Specific Merchant) */}
            <div className="flex items-center gap-1.5 bg-slate-800/80 border border-slate-700 px-3 py-1 rounded-xl text-xs">
              <span className="text-slate-400 font-semibold">View:</span>
              <select
                id="view-select"
                value={selectedMerchantId}
                onChange={(e) => setSelectedMerchantId(e.target.value)}
                className="bg-transparent text-white font-bold focus:outline-none cursor-pointer"
              >
                <option value="" className="bg-slate-900 text-white">All Merchants (Aggregated)</option>
                {merchants.length > 0 && (
                  <optgroup label="Merchants" className="bg-slate-900 text-slate-400">
                    {merchants.map((m) => (
                      <option key={m.id} value={m.id} className="bg-slate-900 text-white">
                        {m.name} ({m.currency})
                      </option>
                    ))}
                  </optgroup>
                )}
              </select>
            </div>
          </div>

          {/* Right: Storefront Preview, User & Log Out */}
          <div className="flex items-center gap-3 shrink-0">
            <Link
              to="/"
              target="_blank"
              rel="noopener noreferrer"
              className="text-slate-400 hover:text-slate-200 text-xs font-semibold px-2.5 py-1 rounded-lg hover:bg-slate-800 transition flex items-center gap-1"
              title="Preview Customer Storefront in new tab"
            >
              <span>Storefront</span>
              <span className="text-[10px]">↗</span>
            </Link>

            {/* Auth Identity & Log Out OR Sign In */}
            {user ? (
              <div className="flex items-center gap-2 pl-3 border-l border-slate-700">
                <span className="text-xs text-slate-300 font-medium max-w-[140px] truncate" title={user.email}>
                  {user.email}
                </span>
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                  user.role === "COMMERCE_ADMIN"
                    ? "bg-purple-900/70 text-purple-300 border-purple-700/60"
                    : "bg-emerald-900/70 text-emerald-300 border-emerald-700/60"
                }`}>
                  {user.role === "COMMERCE_ADMIN" ? "Admin" : "Customer"}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    logout();
                    navigate("/", { replace: true });
                  }}
                  className="bg-slate-800 hover:bg-rose-950/50 hover:text-rose-300 hover:border-rose-800/60 border border-slate-700 text-slate-300 px-3 py-1.5 rounded-xl text-xs font-semibold transition shadow-sm"
                >
                  Log Out
                </button>
              </div>
            ) : (
              <div className="flex items-center gap-2 pl-3 border-l border-slate-700">
                <Link
                  to="/login"
                  className="bg-blue-600 hover:bg-blue-500 text-white px-3.5 py-1.5 rounded-xl text-xs font-bold transition shadow"
                >
                  Sign In
                </Link>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="max-w-7xl mx-auto px-6 py-8 flex-1 w-full space-y-8">
        {/* Title Bar */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-800/80 pb-5">
          <div>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-2xl sm:text-3xl font-black text-white tracking-tight">
                {isAllMerchants ? "Commerce Command Center" : "Merchant Command Center"}
              </h1>
              {isAllMerchants ? (
                <span className="bg-gradient-to-r from-purple-900/80 to-indigo-900/80 border border-purple-700/60 text-purple-200 text-xs font-black px-3 py-1 rounded-full uppercase tracking-wider shadow-sm">
                  ALL MERCHANTS ({merchants.length})
                </span>
              ) : (
                <span className="bg-blue-950/80 border border-blue-800 text-blue-400 text-xs font-bold px-3 py-1 rounded-full uppercase">
                  {selectedMerchant?.name}
                </span>
              )}
            </div>
            <p className="text-slate-400 text-xs sm:text-sm mt-1.5 max-w-3xl leading-relaxed">
              {isAllMerchants
                ? `Combined performance, inventory intelligence, negotiation analytics, bundles, and growth actions across ${merchants.length} merchants in ${selectedCommerce?.name || "this commerce"}.`
                : `Performance and growth intelligence for ${selectedMerchant?.name}.`}
            </p>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={fetchAnalytics}
              disabled={loading}
              className="bg-slate-900 hover:bg-slate-800 border border-slate-700 hover:border-slate-600 text-slate-200 text-xs font-bold px-4 py-2.5 rounded-xl transition flex items-center gap-2 shadow-sm disabled:opacity-50"
            >
              <span className={loading ? "animate-spin" : ""}>🔄</span>
              <span>{loading ? "Refreshing..." : "Refresh"}</span>
            </button>
          </div>
        </div>

        {/* View Filter Tabs Toolbar */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1 -mt-2">
          <div className="flex bg-slate-900/90 border border-slate-800 rounded-2xl p-1 text-xs font-semibold gap-1.5 shadow-md shrink-0">
            <button
              onClick={() => setActiveTab("all")}
              className={`px-3.5 py-1.5 rounded-xl transition ${
                activeTab === "all"
                  ? "bg-purple-600 text-white shadow-md font-bold"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
              }`}
            >
              All Views
            </button>
            {isAllMerchants && (
              <button
                onClick={() => setActiveTab("merchants_perf")}
                className={`px-3.5 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
                  activeTab === "merchants_perf"
                    ? "bg-purple-600 text-white shadow-md font-bold"
                    : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
                }`}
              >
                <span>🏬</span>
                <span>Merchants ({merchantPerformance.length})</span>
              </button>
            )}
            <button
              onClick={() => setActiveTab("growth_actions")}
              className={`px-3.5 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
                activeTab === "growth_actions"
                  ? "bg-purple-600 text-white shadow-md font-bold"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
              }`}
            >
              <span>🚀</span>
              <span>Growth Actions ({growthActions.filter((a) => a.status !== "DISMISSED").length})</span>
            </button>
            <button
              onClick={() => setActiveTab("bundles")}
              className={`px-3.5 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
                activeTab === "bundles"
                  ? "bg-purple-600 text-white shadow-md font-bold"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
              }`}
            >
              <span>🎁</span>
              <span>Bundles ({bundlesList.length})</span>
            </button>
            <button
              onClick={() => setActiveTab("growth_opps")}
              className={`px-3.5 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
                activeTab === "growth_opps"
                  ? "bg-purple-600 text-white shadow-md font-bold"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
              }`}
            >
              <span>🔥</span>
              <span>Opportunities</span>
            </button>
            <button
              onClick={() => setActiveTab("inventory")}
              className={`px-3.5 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
                activeTab === "inventory"
                  ? "bg-purple-600 text-white shadow-md font-bold"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
              }`}
            >
              <span>📦</span>
              <span>Inventory Cover</span>
            </button>
            <button
              onClick={() => setActiveTab("negotiations")}
              className={`px-3.5 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
                activeTab === "negotiations"
                  ? "bg-purple-600 text-white shadow-md font-bold"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
              }`}
            >
              <span>⚡</span>
              <span>Haggle Funnel</span>
            </button>
          </div>
        </div>

        {/* Growth Success Alert Banner */}
        {growthSuccessMsg && (
          <div className="bg-blue-950/90 border border-blue-600 text-blue-200 px-6 py-4 rounded-2xl text-sm font-bold flex items-center gap-3 shadow-xl animate-fade-in">
            <span className="text-xl">🚀</span>
            <span>{growthSuccessMsg}</span>
          </div>
        )}

        {/* Bundle Success Alert Banner */}
        {bundleSuccessMsg && (
          <div className="bg-emerald-950/80 border border-emerald-700 text-emerald-300 px-6 py-4 rounded-2xl text-sm font-bold flex items-center gap-3 shadow-lg animate-fade-in">
            <span className="text-xl">✓</span>
            <span>{bundleSuccessMsg}</span>
          </div>
        )}

        {/* Loading State */}
        {loading && (
          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-16 text-center space-y-4">
            <div className="animate-spin w-10 h-10 border-4 border-blue-500 border-t-transparent rounded-full mx-auto"></div>
            <p className="text-slate-400 font-medium">Synchronizing authoritative commerce actions & metrics...</p>
          </div>
        )}

        {/* Error State */}
        {!loading && error && (
          <div className="bg-red-950/50 border border-red-800 text-red-300 rounded-2xl p-8 text-center space-y-4 shadow-xl">
            <div className="text-3xl">⚠️</div>
            <p className="text-lg font-bold text-red-200">Unable to load command center</p>
            <p className="text-sm text-red-300 max-w-md mx-auto">{error}</p>
            <button
              onClick={fetchAnalytics}
              className="bg-red-900/80 hover:bg-red-800 text-white text-sm font-semibold px-6 py-2.5 rounded-xl transition"
            >
              Try Again
            </button>
          </div>
        )}

        {/* Loaded Content */}
        {!loading && !error && overview && (
          <>
            {/* 1. TOP-LEVEL GROWTH CARDS */}
            {(activeTab === "all" || activeTab === "growth") && (
              <section className="space-y-4">
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-400">
                  Business Growth & Realized Revenue {isAllMerchants ? "(Aggregated)" : ""}
                </h2>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                  <div className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-2xl p-6 shadow-md transition">
                    <div className="flex items-center justify-between text-slate-400 mb-2">
                      <span className="text-xs font-bold uppercase tracking-wider">Total Revenue</span>
                      <span className="text-lg">💰</span>
                    </div>
                    <p className="text-3xl font-black text-emerald-400">
                      {formatCurrency(overview.total_revenue, activeCurrency)}
                    </p>
                    <p className="text-xs text-slate-400 mt-2">
                      From {overview.completed_orders} paid & completed orders
                    </p>
                  </div>

                  <div className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-2xl p-6 shadow-md transition">
                    <div className="flex items-center justify-between text-slate-400 mb-2">
                      <span className="text-xs font-bold uppercase tracking-wider">Total Orders</span>
                      <span className="text-lg">📦</span>
                    </div>
                    <p className="text-3xl font-black text-white">
                      {overview.total_orders}
                    </p>
                    <div className="flex items-center gap-2 text-xs text-slate-400 mt-2">
                      <span className="text-emerald-400 font-semibold">{overview.completed_orders} paid</span>
                      <span>•</span>
                      <span className="text-amber-400">{overview.pending_orders} pending</span>
                    </div>
                  </div>

                  <div className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-2xl p-6 shadow-md transition">
                    <div className="flex items-center justify-between text-slate-400 mb-2">
                      <span className="text-xs font-bold uppercase tracking-wider">Total Profit</span>
                      <span className="text-lg">📈</span>
                    </div>
                    <p className="text-3xl font-black text-blue-400">
                      {formatCurrency(overview.total_profit, activeCurrency)}
                    </p>
                    <p className="text-xs text-slate-400 mt-2">
                      Revenue minus product cost prices
                    </p>
                  </div>

                  <div className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-2xl p-6 shadow-md transition">
                    <div className="flex items-center justify-between text-slate-400 mb-2">
                      <span className="text-xs font-bold uppercase tracking-wider">Average Order Value</span>
                      <span className="text-lg">🎯</span>
                    </div>
                    <p className="text-3xl font-black text-indigo-300">
                      {formatCurrency(overview.average_order_value, activeCurrency)}
                    </p>
                    <p className="text-xs text-slate-400 mt-2">
                      Mean revenue per completed order
                    </p>
                  </div>
                </div>
              </section>
            )}

            {/* 2. MERCHANT PERFORMANCE BREAKDOWN (New in All Merchants view) */}
            {isAllMerchants && (activeTab === "all" || activeTab === "merchants_perf") && (
              <section className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold uppercase tracking-wider text-blue-400 flex items-center gap-2">
                    <span>🏬</span>
                    <span>Merchant Performance Breakdown</span>
                  </h2>
                  <span className="text-xs font-bold text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1 rounded-full">
                    {merchantPerformance.length} Active Merchants
                  </span>
                </div>

                {merchantPerformance.length === 0 ? (
                  <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center text-slate-400 text-sm">
                    No merchants found in this commerce.
                  </div>
                ) : (
                  <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-lg">
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-950/80 border-b border-slate-800 text-slate-400 uppercase font-mono">
                          <tr>
                            <th className="px-5 py-3.5 font-bold">Merchant</th>
                            <th className="px-5 py-3.5 font-bold text-right">Revenue</th>
                            <th className="px-5 py-3.5 font-bold text-center">Orders</th>
                            <th className="px-5 py-3.5 font-bold text-right">Profit</th>
                            <th className="px-5 py-3.5 font-bold text-center">Catalog</th>
                            <th className="px-5 py-3.5 font-bold text-center">Avail Stock</th>
                            <th className="px-5 py-3.5 font-bold text-center">Haggle Sessions</th>
                            <th className="px-5 py-3.5 font-bold text-center">Actions</th>
                            <th className="px-5 py-3.5 font-bold text-right">Drill Down</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/60">
                          {merchantPerformance.map((m) => (
                            <tr key={m.merchant_id} className="hover:bg-slate-800/40 transition">
                              <td className="px-5 py-4 font-bold text-white flex items-center gap-2">
                                <span className="w-2 h-2 rounded-full bg-blue-500"></span>
                                <span>{m.merchant_name}</span>
                              </td>
                              <td className="px-5 py-4 font-bold text-emerald-400 text-right font-mono">
                                {formatCurrency(m.revenue, activeCurrency)}
                              </td>
                              <td className="px-5 py-4 text-center font-semibold text-slate-200">
                                {m.orders}
                              </td>
                              <td className="px-5 py-4 font-bold text-blue-400 text-right font-mono">
                                {formatCurrency(m.profit, activeCurrency)}
                              </td>
                              <td className="px-5 py-4 text-center text-slate-300">
                                {m.products} products
                              </td>
                              <td className="px-5 py-4 text-center text-slate-300 font-mono">
                                {m.available_inventory} units
                              </td>
                              <td className="px-5 py-4 text-center text-indigo-300 font-semibold">
                                {m.negotiation_sessions}
                              </td>
                              <td className="px-5 py-4 text-center">
                                <span className="bg-blue-950 border border-blue-800 text-blue-300 font-bold px-2 py-0.5 rounded-full text-[10px]">
                                  {m.growth_actions} active
                                </span>
                              </td>
                              <td className="px-5 py-4 text-right">
                                <button
                                  onClick={() => setSelectedMerchantId(m.merchant_id)}
                                  className="bg-slate-800 hover:bg-blue-600 text-slate-200 hover:text-white font-bold px-3 py-1.5 rounded-xl transition text-[11px] shadow"
                                >
                                  Drill Down →
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </section>
            )}

            {/* 3. GROWTH ACTION CENTER */}
            {(activeTab === "all" || activeTab === "growth_actions") && (
              <section className="space-y-5">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-800 pb-4">
                  <div>
                    <h2 className="text-lg font-black tracking-tight text-white flex items-center gap-2">
                      <span className="text-xl">🚀</span>
                      <span>Growth Action Center</span>
                      <span className="text-xs bg-blue-900/60 border border-blue-700 text-blue-300 font-bold px-2.5 py-0.5 rounded-full">
                        {growthActions.filter((a) => a.status !== "DISMISSED").length} Active Opportunities
                      </span>
                    </h2>
                    <p className="text-xs text-slate-400 mt-1">
                      Deterministic opportunity scoring with AI strategic guidance and one-click authoritative backend execution.
                    </p>
                  </div>

                  {/* Filter Chips */}
                  <div className="flex items-center gap-1.5 flex-wrap bg-slate-900 p-1 rounded-xl border border-slate-800 text-xs">
                    {[
                      { id: "ALL", label: "All" },
                      { id: "HIGH", label: "🔥 High Priority" },
                      { id: "BUNDLE", label: "🎁 Bundles" },
                      { id: "MARGIN", label: "💰 Margin" },
                      { id: "RESTOCK", label: "📦 Restock" },
                      { id: "COMPLETED", label: "✅ Completed" },
                    ].map((f) => (
                      <button
                        key={f.id}
                        onClick={() => setGrowthActionFilter(f.id)}
                        className={`px-3 py-1 rounded-lg font-semibold transition ${
                          growthActionFilter === f.id
                            ? "bg-blue-600 text-white shadow"
                            : "text-slate-400 hover:text-slate-200"
                        }`}
                      >
                        {f.label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Growth Action Cards Grid */}
                {(() => {
                  const filteredActions = growthActions.filter((a) => {
                    if (growthActionFilter === "HIGH") return a.priority === "HIGH" && a.status !== "DISMISSED";
                    if (growthActionFilter === "BUNDLE") return a.type === "BUNDLE_RECOMMENDATION";
                    if (growthActionFilter === "MARGIN") return a.type === "MARGIN_OPTIMIZATION";
                    if (growthActionFilter === "RESTOCK") return a.type === "RESTOCK_RECOMMENDATION";
                    if (growthActionFilter === "COMPLETED") return a.status === "COMPLETED";
                    return a.status !== "DISMISSED";
                  });

                  if (filteredActions.length === 0) {
                    return (
                      <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-8 text-center space-y-2">
                        <span className="text-3xl">✨</span>
                        <p className="text-sm font-bold text-slate-300">No matching growth actions found</p>
                        <p className="text-xs text-slate-500">All opportunities in this category have been completed or dismissed.</p>
                      </div>
                    );
                  }

                  return (
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
                      {filteredActions.map((action) => {
                        const isHigh = action.priority === "HIGH";
                        const isCompleted = action.status === "COMPLETED";
                        const isExecuting = executingActionId === action.id;

                        const priorityBadge =
                          action.priority === "HIGH"
                            ? "bg-red-950/80 text-red-400 border-red-800"
                            : action.priority === "MEDIUM"
                            ? "bg-amber-950/80 text-amber-400 border-amber-800"
                            : "bg-blue-950/80 text-blue-400 border-blue-800";

                        const typeLabel =
                          action.type === "BUNDLE_RECOMMENDATION"
                            ? "🎁 BUNDLE OPPORTUNITY"
                            : action.type === "MARGIN_OPTIMIZATION"
                            ? "💰 MARGIN TIGHTENING"
                            : action.type === "RESTOCK_RECOMMENDATION"
                            ? "📦 RESTOCK ALERT"
                            : action.type === "NEGOTIATION_OPTIMIZATION"
                            ? "⚡ NEGOTIATION CONVERSION"
                            : "📈 PRODUCT GROWTH";

                        return (
                          <div
                            key={action.id}
                            className={`bg-gradient-to-br from-slate-900 via-slate-900 to-slate-950 border rounded-2xl p-5 shadow-lg transition flex flex-col justify-between space-y-4 hover:border-blue-700/60 ${
                              isHigh
                                ? "border-red-900/60 ring-1 ring-red-500/20"
                                : isCompleted
                                ? "border-emerald-800/40 opacity-80"
                                : "border-slate-800"
                            }`}
                          >
                            <div className="space-y-3">
                              {/* Card Header Badges */}
                              <div className="flex items-center justify-between gap-2 flex-wrap">
                                <span className={`text-[10px] font-black px-2.5 py-0.5 rounded-full border uppercase tracking-wider ${priorityBadge}`}>
                                  {action.priority} PRIORITY
                                </span>
                                {action.merchant_name && (
                                  <span className="text-[10px] font-bold text-slate-400 bg-slate-800 px-2 py-0.5 rounded-md border border-slate-700">
                                    {action.merchant_name}
                                  </span>
                                )}
                                <span className={`text-[10px] font-bold px-2 py-0.5 rounded-md border font-mono ${
                                  isCompleted
                                    ? "bg-emerald-950 text-emerald-400 border-emerald-800"
                                    : action.status === "ACCEPTED"
                                    ? "bg-blue-950 text-blue-400 border-blue-800"
                                    : action.status === "REVIEWED"
                                    ? "bg-purple-950 text-purple-400 border-purple-800"
                                    : "bg-slate-800 text-slate-400 border-slate-700"
                                }`}>
                                  {action.status}
                                </span>
                              </div>

                              <div className="text-[11px] font-bold text-blue-400 uppercase tracking-wider">
                                {typeLabel}
                              </div>

                              <h3 className="text-base font-bold text-white leading-snug">
                                {action.title}
                              </h3>

                              <p className="text-xs text-slate-300 leading-relaxed">
                                {action.summary}
                              </p>

                              {/* AI Explanation Box */}
                              {action.ai_explanation && (
                                <div className="bg-slate-950/70 border border-slate-800/80 rounded-xl p-3 space-y-1.5 text-xs">
                                  <div className="text-purple-300 font-semibold flex items-center gap-1.5">
                                    <span>💡</span>
                                    <span>Strategic Rationale</span>
                                  </div>
                                  <p className="text-slate-300 text-[11px] leading-relaxed">
                                    {action.ai_explanation.why_it_matters}
                                  </p>
                                </div>
                              )}

                              {/* Estimated Impact Pill */}
                              {action.estimated_impact?.estimated_revenue_impact && (
                                <div className="bg-gradient-to-r from-emerald-950/40 to-slate-950 border border-emerald-800/40 rounded-lg px-3 py-1.5 flex justify-between items-center text-xs">
                                  <span className="text-slate-400">Projected Revenue Lift:</span>
                                  <span className="text-emerald-400 font-bold font-mono">
                                    +{formatCurrency(action.estimated_impact.estimated_revenue_impact, activeCurrency)}
                                  </span>
                                </div>
                              )}
                            </div>

                            {/* Card Footer Actions */}
                            <div className="pt-3 border-t border-slate-800 flex items-center justify-between gap-2">
                              {isCompleted ? (
                                <div className="w-full text-center text-xs font-bold text-emerald-400 py-1.5 bg-emerald-950/40 border border-emerald-800/50 rounded-xl">
                                  ✓ Action Executed & Applied
                                </div>
                              ) : (
                                <>
                                  <button
                                    onClick={() => setSelectedGrowthAction(action)}
                                    className="text-xs text-slate-400 hover:text-white font-semibold px-2.5 py-2 hover:bg-slate-800 rounded-xl transition"
                                  >
                                    Review
                                  </button>

                                  <div className="flex items-center gap-1.5">
                                    <button
                                      onClick={() => handleStatusTransition(action, "DISMISSED")}
                                      title="Dismiss this recommendation"
                                      className="text-xs text-slate-500 hover:text-red-400 font-bold px-2 py-2 rounded-xl transition"
                                    >
                                      ✕
                                    </button>

                                    <button
                                      onClick={() => handleExecuteGrowthAction(action)}
                                      disabled={isExecuting}
                                      className="bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs font-black px-3.5 py-2 rounded-xl transition shadow flex items-center gap-1.5 disabled:opacity-50"
                                    >
                                      <span>{isExecuting ? "Executing..." : "⚡ Execute"}</span>
                                    </button>
                                  </div>
                                </>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  );
                })()}
              </section>
            )}

            {/* 4. ACTIVE & INACTIVE STORE BUNDLES */}
            {(activeTab === "all" || activeTab === "bundles") && (
              <section className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-bold uppercase tracking-wider text-emerald-400 flex items-center gap-2">
                      <span>🎁</span>
                      <span>Active Storefront Bundles {isAllMerchants ? "(All Merchants)" : ""}</span>
                    </h2>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Merchant & Commerce bundles configured with deterministic policy pricing.
                    </p>
                  </div>
                  <span className="text-xs font-bold text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1 rounded-full">
                    {bundlesList.filter((b) => b.active).length} Active Bundles
                  </span>
                </div>

                {bundlesList.length === 0 ? (
                  <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center text-slate-400 text-sm space-y-2">
                    <p className="font-semibold text-slate-300">No storefront bundles created yet.</p>
                    <p className="text-xs text-slate-500">
                      Use the Bundle Opportunities section below to convert frequent co-purchases into live promotions with a single click.
                    </p>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
                    {bundlesList.map((b) => {
                      const bundleId = b.bundle_id || b.id;
                      return (
                        <div
                          key={bundleId}
                          className={`bg-slate-900 border rounded-2xl p-6 shadow-md transition flex flex-col justify-between space-y-4 ${
                            b.active ? "border-slate-800 hover:border-emerald-800/80" : "border-slate-800/50 opacity-60"
                          }`}
                        >
                          <div className="space-y-3">
                            <div className="flex items-center justify-between">
                              <span
                                className={`text-[11px] font-extrabold px-2.5 py-0.5 rounded-full border ${
                                  b.active
                                    ? "bg-emerald-950 text-emerald-400 border-emerald-800"
                                    : "bg-slate-800 text-slate-400 border-slate-700"
                                }`}
                              >
                                {b.active ? "ACTIVE" : "INACTIVE"}
                              </span>
                              <span className="text-xs font-bold text-emerald-400">
                                {parseFloat(b.discount_percent || 0).toFixed(1)}% OFF
                              </span>
                            </div>

                            <h3 className="text-base font-bold text-white leading-snug">{b.name}</h3>

                            {/* Included Products */}
                            {b.products && b.products.length > 0 && (
                              <div className="bg-slate-950/80 rounded-xl p-3 space-y-1.5 border border-slate-800/60 text-xs">
                                {b.products.map((p) => (
                                  <div key={p.id} className="flex justify-between items-center text-slate-300">
                                    <span>{p.name}</span>
                                    <span className="text-slate-400">{formatCurrency(p.price, activeCurrency)}</span>
                                  </div>
                                ))}
                              </div>
                            )}

                            {/* Pricing details */}
                            <div className="flex justify-between items-baseline pt-1">
                              <div>
                                <span className="text-[11px] text-slate-500 block">Catalog Total</span>
                                <span className="text-sm font-semibold text-slate-400 line-through">
                                  {formatCurrency(b.original_price, activeCurrency)}
                                </span>
                              </div>
                              <div className="text-right">
                                <span className="text-[11px] text-emerald-400 font-semibold block">Bundle Price</span>
                                <span className="text-2xl font-black text-emerald-300">
                                  {formatCurrency(b.bundle_price, activeCurrency)}
                                </span>
                              </div>
                            </div>
                          </div>

                          <div className="pt-3 border-t border-slate-800/80 flex items-center justify-between gap-3">
                            <div className="flex items-center gap-3">
                              <span className="text-xs text-slate-400">
                                Save {formatCurrency(b.savings, activeCurrency)}
                              </span>
                              {b.active && (
                                <Link
                                  to={`/bundles/${bundleId}`}
                                  target="_blank"
                                  className="text-xs text-indigo-400 hover:text-indigo-300 font-semibold"
                                >
                                  View Storefront ↗
                                </Link>
                              )}
                            </div>
                            <button
                              onClick={() => handleToggleBundleActive(bundleId, b.active, b.merchant_id)}
                              className={`text-xs font-extrabold px-4 py-2 rounded-xl transition ${
                                b.active
                                  ? "bg-slate-800 hover:bg-red-950 text-slate-300 hover:text-red-400 border border-slate-700"
                                  : "bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-black"
                              }`}
                            >
                              {b.active ? "Deactivate" : "Activate"}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            )}

            {/* 5. CO-PURCHASE BUNDLE OPPORTUNITIES */}
            {bundleOppsData && (activeTab === "all" || activeTab === "growth_opps") && (
              <section className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-bold uppercase tracking-wider text-amber-400 flex items-center gap-2">
                      <span>🔥</span>
                      <span>Co-Purchase Bundle Opportunities {isAllMerchants ? "(All Merchants)" : ""}</span>
                    </h2>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Deterministic discovery of products frequently bought together. Click "Create Bundle" to review and activate.
                    </p>
                  </div>
                  <span className="text-xs font-bold text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1 rounded-full">
                    {bundleOppsData.total_opportunities || 0} Opportunities Detected
                  </span>
                </div>

                {(!bundleOppsData.opportunities || bundleOppsData.opportunities.length === 0) ? (
                  <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center text-slate-400 text-sm space-y-2">
                    <p className="font-semibold text-slate-300">No frequent co-purchases detected yet.</p>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    {bundleOppsData.opportunities.map((opp, idx) => {
                      const statusColor =
                        opp.status === "STRONG_BUNDLE_OPPORTUNITY"
                          ? "bg-emerald-950 text-emerald-400 border-emerald-800"
                          : opp.status === "RECOMMENDED"
                          ? "bg-blue-950 text-blue-400 border-blue-800"
                          : opp.status === "DEFERRED_LOW_INVENTORY"
                          ? "bg-amber-950 text-amber-400 border-amber-800"
                          : "bg-red-950 text-red-400 border-red-800";

                      return (
                        <div
                          key={idx}
                          className="bg-slate-900 border border-slate-800 hover:border-amber-800/60 rounded-2xl p-6 shadow-md transition flex flex-col justify-between space-y-5"
                        >
                          <div className="space-y-4">
                            <div className="flex items-center justify-between gap-2">
                              <span className={`text-xs font-bold px-3 py-1 rounded-full border ${statusColor}`}>
                                {opp.status?.replace(/_/g, " ")}
                              </span>
                              {opp.merchant_name && (
                                <span className="text-xs font-semibold text-slate-400 bg-slate-950 px-2.5 py-0.5 rounded-md border border-slate-800">
                                  {opp.merchant_name}
                                </span>
                              )}
                              <span className="text-xs font-extrabold text-amber-400 bg-amber-950/60 border border-amber-800/60 px-3 py-1 rounded-full">
                                Score: {opp.opportunity_score} / 100
                              </span>
                            </div>

                            {/* Products Pair Grid */}
                            <div className="bg-slate-950/80 border border-slate-800 rounded-xl p-4 flex items-center justify-between gap-4">
                              <div className="flex-1">
                                <span className="text-[11px] text-slate-400 font-semibold uppercase">Product A</span>
                                <p className="text-sm font-bold text-white mt-0.5">{opp.product_a.name}</p>
                                <span className="text-xs text-slate-400">{formatCurrency(opp.product_a.price, activeCurrency)}</span>
                              </div>
                              <div className="text-xl text-slate-600 font-black">+</div>
                              <div className="flex-1 text-right">
                                <span className="text-[11px] text-slate-400 font-semibold uppercase">Product B</span>
                                <p className="text-sm font-bold text-white mt-0.5">{opp.product_b.name}</p>
                                <span className="text-xs text-slate-400">{formatCurrency(opp.product_b.price, activeCurrency)}</span>
                              </div>
                            </div>

                            {/* Metrics Breakdown */}
                            <div className="grid grid-cols-3 gap-3 text-center bg-slate-950/40 border border-slate-800/60 rounded-xl p-3">
                              <div>
                                <span className="text-[11px] text-slate-400 block">Co-Purchases</span>
                                <span className="text-base font-extrabold text-white mt-0.5 block">
                                  {opp.times_bought_together} times
                                </span>
                              </div>
                              <div>
                                <span className="text-[11px] text-slate-400 block">Catalog Total</span>
                                <span className="text-base font-semibold text-slate-400 line-through mt-0.5 block">
                                  {formatCurrency(opp.original_total, activeCurrency)}
                                </span>
                              </div>
                              <div>
                                <span className="text-[11px] text-emerald-400 block font-semibold">Suggested Bundle</span>
                                <span className="text-base font-black text-emerald-400 mt-0.5 block">
                                  {formatCurrency(opp.suggested_bundle_price, activeCurrency)}
                                </span>
                              </div>
                            </div>

                            <p className="text-xs text-slate-300 italic">
                              "{opp.reason}"
                            </p>
                          </div>

                          <div className="pt-2 border-t border-slate-800/80 flex items-center justify-between gap-3">
                            <span className="text-xs text-emerald-400 font-semibold">
                              Save {formatCurrency(opp.savings, activeCurrency)} ({parseFloat(opp.discount_percent || 0).toFixed(1)}% off)
                            </span>
                            <button
                              onClick={() => openCreateModalForOpp(opp)}
                              className="bg-amber-600 hover:bg-amber-500 text-slate-950 text-xs font-black px-4 py-2.5 rounded-xl transition shadow-sm"
                            >
                              Create Bundle →
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            )}

            {/* 6. INVENTORY INTELLIGENCE */}
            {inventoryData && (activeTab === "all" || activeTab === "inventory") && (
              <section className="space-y-6">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-bold uppercase tracking-wider text-blue-400 flex items-center gap-2">
                      <span>📦</span>
                      <span>Inventory Intelligence & Restock Prioritization {isAllMerchants ? "(All Merchants)" : ""}</span>
                    </h2>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Days of stock cover based on {inventoryData.analysis_period_days}-day sales velocity.
                    </p>
                  </div>
                  <span className="text-xs font-bold text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1 rounded-full">
                    {inventoryData.summary.total_products} Products Monitored
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                  <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-400 block mb-1">
                      Total Units in Stock
                    </span>
                    <p className="text-3xl font-black text-white">
                      {inventoryData.summary.total_units}
                    </p>
                  </div>

                  <div className="bg-gradient-to-br from-slate-900 to-emerald-950/30 border border-emerald-800/60 rounded-2xl p-5 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-emerald-400 block mb-1">
                      Available Stock
                    </span>
                    <p className="text-3xl font-black text-emerald-300">
                      {inventoryData.summary.available_units}
                    </p>
                    <p className="text-xs text-slate-400 mt-1">
                      {inventoryData.summary.reserved_units} units reserved
                    </p>
                  </div>

                  <div className="bg-gradient-to-br from-slate-900 to-amber-950/30 border border-amber-800/60 rounded-2xl p-5 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-amber-400 block mb-1">
                      Low Stock Alerts
                    </span>
                    <p className="text-3xl font-black text-amber-300">
                      {inventoryData.summary.low_stock_products}
                    </p>
                  </div>

                  <div className="bg-gradient-to-br from-slate-900 to-red-950/30 border border-red-800/60 rounded-2xl p-5 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-red-400 block mb-1">
                      Out of Stock
                    </span>
                    <p className="text-3xl font-black text-red-300">
                      {inventoryData.summary.out_of_stock_products}
                    </p>
                  </div>

                  <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-indigo-400 block mb-1">
                      Overstocked
                    </span>
                    <p className="text-3xl font-black text-white">
                      {inventoryData.summary.overstocked_products}
                    </p>
                  </div>
                </div>
              </section>
            )}

            {/* 7. HAGGLE NEGOTIATION FUNNEL */}
            {negotiationsData && (activeTab === "all" || activeTab === "negotiations") && (
              <section className="space-y-6">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold uppercase tracking-wider text-emerald-400 flex items-center gap-2">
                    <span>⚡</span>
                    <span>Haggle Negotiation Performance & Conversion {isAllMerchants ? "(All Merchants)" : ""}</span>
                  </h2>
                  <span className="text-xs font-bold text-slate-400 bg-slate-900 border border-slate-800 px-3 py-1 rounded-full">
                    {negotiationsData.funnel.total} Total Sessions
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                  <div className="bg-gradient-to-br from-slate-900 to-emerald-950/40 border border-emerald-800/60 rounded-2xl p-6 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-emerald-400 block mb-1">
                      Negotiated Revenue
                    </span>
                    <p className="text-3xl font-black text-emerald-300">
                      {formatCurrency(negotiationsData.revenue.negotiated_revenue, activeCurrency)}
                    </p>
                    <p className="text-xs text-slate-400 mt-2">
                      From {negotiationsData.revenue.negotiated_orders} completed deals
                    </p>
                  </div>

                  <div className="bg-gradient-to-br from-slate-900 to-blue-950/40 border border-blue-800/60 rounded-2xl p-6 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-blue-400 block mb-1">
                      Negotiated Profit
                    </span>
                    <p className="text-3xl font-black text-blue-300">
                      {formatCurrency(negotiationsData.revenue.negotiated_profit, activeCurrency)}
                    </p>
                    <p className="text-xs text-slate-400 mt-2">
                      Protected margin above cost floor
                    </p>
                  </div>

                  <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-indigo-400 block mb-1">
                      Haggle Revenue Share
                    </span>
                    <p className="text-3xl font-black text-white">
                      {negotiationsData.revenue.haggle_revenue_share}%
                    </p>
                  </div>

                  <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-md">
                    <span className="text-xs font-bold uppercase tracking-wider text-amber-400 block mb-1">
                      Negotiation → Sale
                    </span>
                    <p className="text-3xl font-black text-amber-300">
                      {negotiationsData.funnel.negotiation_to_order_rate}%
                    </p>
                  </div>
                </div>
              </section>
            )}
          </>
        )}

        {/* Phase 10 Confirmation Modal: Explicit Merchant Confirmation for Bundle Creation */}
        {createBundleModal && (
          <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
            <div className="bg-slate-900 border border-slate-800 rounded-3xl max-w-lg w-full p-6 space-y-6 shadow-2xl">
              <div className="flex items-center justify-between border-b border-slate-800 pb-4">
                <div className="flex items-center gap-2">
                  <span className="text-xl">🎁</span>
                  <h3 className="text-lg font-bold text-white">Create Storefront Bundle</h3>
                </div>
                <button
                  onClick={() => setCreateBundleModal(null)}
                  className="text-slate-400 hover:text-white text-lg font-bold"
                >
                  ✕
                </button>
              </div>

              <div className="space-y-4">
                {/* Bundle Name Field */}
                <div>
                  <label className="text-xs text-slate-300 font-semibold uppercase tracking-wider block mb-1.5">
                    Bundle Display Name
                  </label>
                  <input
                    type="text"
                    value={bundleNameInput}
                    onChange={(e) => setBundleNameInput(e.target.value)}
                    placeholder="Enter bundle title..."
                    className="w-full bg-slate-950 border border-slate-700 focus:border-blue-500 rounded-xl px-4 py-2.5 text-sm font-semibold text-white focus:outline-none transition"
                  />
                </div>

                {/* Included Products */}
                <div className="bg-slate-950 rounded-2xl p-4 space-y-3 border border-slate-800">
                  <div className="flex justify-between items-center text-sm">
                    <span className="text-slate-300 font-semibold">{createBundleModal.product_a.name}</span>
                    <span className="text-white font-mono">{formatCurrency(createBundleModal.product_a.price, activeCurrency)}</span>
                  </div>
                  <div className="flex justify-between items-center text-sm">
                    <span className="text-slate-300 font-semibold">{createBundleModal.product_b.name}</span>
                    <span className="text-white font-mono">{formatCurrency(createBundleModal.product_b.price, activeCurrency)}</span>
                  </div>
                  <div className="border-t border-slate-800 pt-2 flex justify-between items-center text-sm font-bold">
                    <span className="text-slate-400">Combined Catalog Total</span>
                    <span className="text-slate-300 font-mono">{formatCurrency(createBundleModal.original_total, activeCurrency)}</span>
                  </div>
                </div>

                {/* Policy-Approved Bundle Pricing */}
                <div className="bg-gradient-to-br from-emerald-950/40 to-slate-950 border border-emerald-800/80 rounded-2xl p-4 space-y-2">
                  <div className="flex justify-between items-center">
                    <span className="text-xs text-emerald-400 font-bold uppercase tracking-wider">Policy-Approved Bundle Price</span>
                    <span className="text-2xl font-black text-emerald-300 font-mono">
                      {formatCurrency(createBundleModal.suggested_bundle_price, activeCurrency)}
                    </span>
                  </div>
                  <div className="flex justify-between items-center text-xs text-slate-300 pt-1 border-t border-emerald-900/50">
                    <span>Discount: {parseFloat(createBundleModal.discount_percent || 0).toFixed(1)}%</span>
                    <span>Customer Savings: {formatCurrency(createBundleModal.savings, activeCurrency)}</span>
                    <span>Protected Margin: {parseFloat(createBundleModal.margin_percent || 0).toFixed(1)}%</span>
                  </div>
                </div>

                <p className="text-xs text-slate-400 leading-relaxed">
                  ℹ️ Authorizing this bundle makes it immediately available on your public storefront. Inventory is NOT deducted or locked until orders are placed.
                </p>
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setCreateBundleModal(null)}
                  disabled={creatingBundle}
                  className="bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold px-4 py-2.5 rounded-xl transition"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleConfirmCreateBundle}
                  disabled={creatingBundle || !bundleNameInput.trim()}
                  className="bg-emerald-600 hover:bg-emerald-500 text-slate-950 text-xs font-black px-5 py-2.5 rounded-xl transition shadow flex items-center gap-2"
                >
                  <span>{creatingBundle ? "Creating..." : "Confirm & Create Bundle"}</span>
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Phase 12 Growth Action Detail & Execution Modal */}
        {selectedGrowthAction && (
          <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
            <div className="bg-slate-900 border border-slate-800 rounded-3xl max-w-2xl w-full p-6 space-y-6 shadow-2xl max-h-[90vh] overflow-y-auto">
              <div className="flex items-center justify-between border-b border-slate-800 pb-4">
                <div className="flex items-center gap-2">
                  <span className="text-2xl">🚀</span>
                  <div>
                    <h3 className="text-lg font-bold text-white">{selectedGrowthAction.title}</h3>
                    <span className="text-xs text-blue-400 font-mono font-semibold uppercase">
                      {selectedGrowthAction.type?.replace("_", " ")}
                    </span>
                  </div>
                </div>
                <button
                  onClick={() => setSelectedGrowthAction(null)}
                  className="text-slate-400 hover:text-white text-lg font-bold"
                >
                  ✕
                </button>
              </div>

              <div className="space-y-4 text-xs">
                {/* Status & Priority */}
                <div className="flex items-center gap-3 flex-wrap">
                  <span className={`text-[11px] font-black px-3 py-1 rounded-full border uppercase ${
                    selectedGrowthAction.priority === "HIGH"
                      ? "bg-red-950 text-red-400 border-red-800"
                      : selectedGrowthAction.priority === "MEDIUM"
                      ? "bg-amber-950 text-amber-400 border-amber-800"
                      : "bg-blue-950 text-blue-400 border-blue-800"
                  }`}>
                    {selectedGrowthAction.priority} Priority
                  </span>
                  {selectedGrowthAction.merchant_name && (
                    <span className="text-[11px] font-bold px-3 py-1 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                      Merchant: {selectedGrowthAction.merchant_name}
                    </span>
                  )}
                  <span className="text-[11px] font-bold px-3 py-1 rounded-full bg-slate-800 text-slate-300 border border-slate-700 font-mono">
                    Status: {selectedGrowthAction.status}
                  </span>
                </div>

                {/* Summary */}
                <div className="bg-slate-950 rounded-2xl p-4 border border-slate-800 space-y-1.5">
                  <span className="text-slate-400 font-bold uppercase tracking-wider text-[10px]">Overview</span>
                  <p className="text-slate-200 text-sm leading-relaxed">{selectedGrowthAction.summary}</p>
                </div>

                {/* AI Strategic Explanation */}
                {selectedGrowthAction.ai_explanation && (
                  <div className="bg-gradient-to-br from-purple-950/30 to-slate-950 border border-purple-800/40 rounded-2xl p-4 space-y-3">
                    <div className="flex items-center gap-2 text-purple-300 font-bold text-xs">
                      <span>💡</span>
                      <span>Strategic Analysis & Recommendation</span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                      <div className="space-y-1">
                        <span className="text-slate-400 text-[10px] font-bold uppercase">What Happened</span>
                        <p className="text-slate-300 text-xs leading-relaxed">{selectedGrowthAction.ai_explanation.what_happened}</p>
                      </div>
                      <div className="space-y-1">
                        <span className="text-slate-400 text-[10px] font-bold uppercase">Why It Matters</span>
                        <p className="text-slate-300 text-xs leading-relaxed">{selectedGrowthAction.ai_explanation.why_it_matters}</p>
                      </div>
                    </div>

                    <div className="border-t border-purple-900/40 pt-2.5 space-y-1">
                      <span className="text-emerald-400 text-[10px] font-bold uppercase">Recommended Execution</span>
                      <p className="text-slate-200 text-xs font-semibold leading-relaxed">{selectedGrowthAction.ai_explanation.recommended_action}</p>
                    </div>
                  </div>
                )}

                {/* Metrics Breakdown */}
                {selectedGrowthAction.metrics && (
                  <div className="bg-slate-950 rounded-2xl p-4 border border-slate-800 space-y-2">
                    <span className="text-slate-400 font-bold uppercase tracking-wider text-[10px]">Authoritative System Metrics</span>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 pt-1">
                      {Object.entries(selectedGrowthAction.metrics).map(([key, val]) => (
                        <div key={key} className="bg-slate-900/80 border border-slate-800 p-2 rounded-xl">
                          <span className="text-[10px] text-slate-500 uppercase block font-mono">{key.replace(/_/g, " ")}</span>
                          <span className="text-xs font-bold text-white font-mono">{String(val)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Projected Impact */}
                {selectedGrowthAction.estimated_impact?.estimated_revenue_impact && (
                  <div className="bg-gradient-to-r from-emerald-950/40 to-slate-950 border border-emerald-800/60 rounded-2xl p-4 flex justify-between items-center">
                    <div>
                      <span className="text-[10px] text-emerald-400 font-bold uppercase tracking-wider block">Projected Financial Benefit</span>
                      <span className="text-xs text-slate-300">Lift from executing this growth action</span>
                    </div>
                    <span className="text-xl font-black text-emerald-300 font-mono">
                      +{formatCurrency(selectedGrowthAction.estimated_impact.estimated_revenue_impact, activeCurrency)}
                    </span>
                  </div>
                )}
              </div>

              {/* Modal Footer Actions */}
              <div className="flex items-center justify-between gap-3 pt-3 border-t border-slate-800">
                <div className="flex items-center gap-2">
                  {selectedGrowthAction.status === "NEW" && (
                    <button
                      type="button"
                      onClick={() => handleStatusTransition(selectedGrowthAction, "REVIEWED")}
                      className="bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold px-3 py-2 rounded-xl transition"
                    >
                      Mark Reviewed
                    </button>
                  )}
                  {selectedGrowthAction.status !== "DISMISSED" && selectedGrowthAction.status !== "COMPLETED" && (
                    <button
                      type="button"
                      onClick={() => {
                        handleStatusTransition(selectedGrowthAction, "DISMISSED");
                        setSelectedGrowthAction(null);
                      }}
                      className="text-slate-500 hover:text-red-400 text-xs font-bold px-3 py-2 transition"
                    >
                      Dismiss
                    </button>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedGrowthAction(null)}
                    className="bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold px-4 py-2.5 rounded-xl transition"
                  >
                    Close
                  </button>
                  {selectedGrowthAction.status !== "COMPLETED" && (
                    <button
                      type="button"
                      onClick={() => handleExecuteGrowthAction(selectedGrowthAction)}
                      disabled={executingActionId === selectedGrowthAction.id}
                      className="bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs font-black px-5 py-2.5 rounded-xl transition shadow flex items-center gap-2"
                    >
                      <span>
                        {executingActionId === selectedGrowthAction.id
                          ? "Executing..."
                          : selectedGrowthAction.type === "BUNDLE_RECOMMENDATION"
                          ? "Authorize & Create Bundle"
                          : selectedGrowthAction.type === "MARGIN_OPTIMIZATION"
                          ? "Apply Margin Policy"
                          : selectedGrowthAction.type === "RESTOCK_RECOMMENDATION"
                          ? "Authorize Restock"
                          : "Confirm & Execute"}
                      </span>
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
