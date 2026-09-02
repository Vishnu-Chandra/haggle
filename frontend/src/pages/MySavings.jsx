import React, { useState, useEffect } from "react";
import { Link } from "react-router-dom";

export default function MySavings() {
  const [savingsData, setSavingsData] = useState(null);
  const [analyticsData, setAnalyticsData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Retrieve customer ID or buyer session
  const customerId = localStorage.getItem("haggle_customer_id") || localStorage.getItem("haggle_session_id") || "guest_customer";

  useEffect(() => {
    async function fetchSavingsAndAnalytics() {
      try {
        setLoading(true);
        const [savingsRes, analyticsRes] = await Promise.all([
          fetch(`http://localhost:8000/api/v1/customers/${customerId}/savings`),
          fetch(`http://localhost:8000/api/v1/customers/${customerId}/analytics`),
        ]);

        if (savingsRes.ok) {
          const sData = await savingsRes.json();
          setSavingsData(sData);
        }
        if (analyticsRes.ok) {
          const aData = await analyticsRes.json();
          setAnalyticsData(aData);
        }
      } catch (err) {
        console.error("Failed to load customer savings:", err);
        setError("Unable to load savings details. Please check back later.");
      } finally {
        setLoading(false);
      }
    }

    fetchSavingsAndAnalytics();
  }, [customerId]);

  const totalSaved = savingsData ? parseFloat(savingsData.total_savings) : 0;
  const negSavings = savingsData ? parseFloat(savingsData.negotiation_savings) : 0;
  const bundleSavings = savingsData ? parseFloat(savingsData.bundle_savings) : 0;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col selection:bg-emerald-500 selection:text-slate-950">
      {/* Header */}
      <header className="border-b border-slate-800 bg-slate-900/60 backdrop-blur sticky top-0 z-30 px-6 py-4">
        <div className="max-w-6xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link to="/" className="text-xl font-black bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent">
              HAGGLE
            </Link>
            <span className="text-xs font-bold text-slate-500 bg-slate-800 px-2.5 py-0.5 rounded-full border border-slate-700">
              Customer Intelligence
            </span>
          </div>
          <div className="flex items-center gap-4">
            <Link
              to="/"
              className="text-xs font-semibold text-slate-400 hover:text-white transition flex items-center gap-1.5"
            >
              ← Back to Storefront
            </Link>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-6xl mx-auto px-6 py-8 w-full flex-1 space-y-8">
        {/* Hero Section */}
        <div className="bg-gradient-to-br from-emerald-950/50 via-slate-900 to-slate-950 border border-emerald-800/60 rounded-3xl p-8 relative overflow-hidden shadow-2xl">
          <div className="absolute top-0 right-0 w-96 h-96 bg-emerald-500/10 rounded-full blur-3xl pointer-events-none" />
          
          <div className="relative z-10 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
            <div className="space-y-2">
              <span className="text-xs font-black text-emerald-400 uppercase tracking-wider bg-emerald-950/80 px-3 py-1 rounded-full border border-emerald-800">
                💰 Customer Savings Summary
              </span>
              <h1 className="text-3xl sm:text-4xl font-black text-white tracking-tight">
                Your Haggle Savings
              </h1>
              <p className="text-sm text-slate-300 max-w-xl leading-relaxed">
                Track real, verified savings earned through AI-native price negotiations and curated multi-product bundles.
              </p>
            </div>

            <div className="bg-slate-950/80 border border-emerald-500/40 rounded-2xl p-6 text-right shadow-lg">
              <span className="text-xs font-bold text-slate-400 uppercase tracking-wider block">
                Total Realized Savings
              </span>
              <div className="text-4xl sm:text-5xl font-black text-emerald-300 font-mono tracking-tight my-1">
                ₹{totalSaved.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </div>
              <p className="text-[11px] text-emerald-400 font-medium">
                {totalSaved > 0 ? `You saved ₹${totalSaved.toLocaleString()} by using Haggle!` : "Start negotiating to unlock savings!"}
              </p>
            </div>
          </div>
        </div>

        {/* Metrics Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* Negotiation Savings Card */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-400 font-bold uppercase tracking-wider">
              <span>Negotiation Savings</span>
              <span className="text-base">💬</span>
            </div>
            <div className="text-2xl font-black text-white font-mono">
              ₹{negSavings.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </div>
            <span className="text-xs text-blue-400 font-medium block">
              {savingsData?.negotiated_orders || 0} negotiated orders
            </span>
          </div>

          {/* Bundle Savings Card */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-400 font-bold uppercase tracking-wider">
              <span>Bundle Savings</span>
              <span className="text-base">🎁</span>
            </div>
            <div className="text-2xl font-black text-white font-mono">
              ₹{bundleSavings.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </div>
            <span className="text-xs text-purple-400 font-medium block">
              {savingsData?.bundle_orders || 0} bundle orders
            </span>
          </div>

          {/* Total Purchases */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-400 font-bold uppercase tracking-wider">
              <span>Total Orders</span>
              <span className="text-base">📦</span>
            </div>
            <div className="text-2xl font-black text-white font-mono">
              {analyticsData?.total_purchases || 0}
            </div>
            <span className="text-xs text-slate-400 font-medium block">
              Completed transactions
            </span>
          </div>

          {/* Total Spent */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-400 font-bold uppercase tracking-wider">
              <span>Total Spending</span>
              <span className="text-base">💳</span>
            </div>
            <div className="text-2xl font-black text-slate-300 font-mono">
              ₹{analyticsData ? parseFloat(analyticsData.total_spending).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "0.00"}
            </div>
            <span className="text-xs text-slate-400 font-medium block">
              Net paid after discounts
            </span>
          </div>
        </div>

        {/* Savings History Details */}
        <div className="bg-slate-900/60 border border-slate-800 rounded-3xl p-6 space-y-6">
          <div className="flex items-center justify-between border-b border-slate-800 pb-4">
            <div>
              <h2 className="text-lg font-bold text-white">Recent Deal Savings</h2>
              <p className="text-xs text-slate-400">
                Authoritative breakdown of savings computed from database orders.
              </p>
            </div>
            <span className="text-xs font-mono font-bold text-slate-500">
              {savingsData?.history?.length || 0} Records
            </span>
          </div>

          {loading ? (
            <div className="py-12 text-center text-slate-500 text-sm">
              Loading savings breakdown...
            </div>
          ) : savingsData?.history && savingsData.history.length > 0 ? (
            <div className="space-y-3">
              {savingsData.history.map((item, idx) => (
                <div
                  key={idx}
                  className="bg-slate-950/80 border border-slate-800 hover:border-slate-700 transition rounded-2xl p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className={`text-[10px] font-black uppercase px-2.5 py-0.5 rounded-full border ${
                        item.deal_type === "BUNDLE_DEAL"
                          ? "bg-purple-950 text-purple-400 border-purple-800"
                          : "bg-blue-950 text-blue-400 border-blue-800"
                      }`}>
                        {item.deal_type === "BUNDLE_DEAL" ? "🎁 Bundle Deal" : "💬 Negotiated Deal"}
                      </span>
                      <span className="text-xs font-mono text-slate-500">
                        Order #{item.order_id.slice(0, 8)}
                      </span>
                    </div>
                    <h3 className="text-sm font-bold text-white">{item.title}</h3>
                  </div>

                  <div className="flex items-center gap-6 self-end sm:self-center">
                    <div className="text-right">
                      <span className="text-[10px] text-slate-500 uppercase block font-semibold">Listed Price</span>
                      <span className="text-xs font-mono text-slate-400 line-through">
                        ₹{parseFloat(item.original_price).toFixed(2)}
                      </span>
                    </div>

                    <div className="text-right">
                      <span className="text-[10px] text-slate-500 uppercase block font-semibold">Paid Amount</span>
                      <span className="text-sm font-mono font-bold text-white">
                        ₹{parseFloat(item.paid_amount).toFixed(2)}
                      </span>
                    </div>

                    <div className="bg-emerald-950/60 border border-emerald-800/80 px-3 py-1.5 rounded-xl text-right">
                      <span className="text-[10px] text-emerald-400 font-bold uppercase block">Saved</span>
                      <span className="text-sm font-mono font-black text-emerald-300">
                        +₹{parseFloat(item.saved_amount).toFixed(2)}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="py-12 text-center space-y-3">
              <span className="text-4xl">🏷️</span>
              <h3 className="text-sm font-bold text-white">No Savings History Yet</h3>
              <p className="text-xs text-slate-400 max-w-sm mx-auto">
                Negotiate prices on eligible products or purchase curated bundles to start seeing your savings here!
              </p>
              <Link
                to="/"
                className="inline-block mt-2 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs font-bold px-5 py-2.5 rounded-xl transition"
              >
                Browse Recommended Products
              </Link>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
