import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import api from "../services/api";

export default function Audit() {
  const { id } = useParams(); // negotiation_id
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [auditData, setAuditData] = useState(null);
  const [product, setProduct] = useState(null);
  const [expandedEvents, setExpandedEvents] = useState({});

  // --------------------------------------------------
  // Fetch Audit Log & Product on Mount
  // --------------------------------------------------
  useEffect(() => {
    async function loadAuditTrail() {
      try {
        // 1. Fetch audit log
        const auditResponse = await api.get(`/negotiations/${id}/audit`);
        setAuditData(auditResponse.data);

        // 2. Resolve product details
        const productsResponse = await api.get("/products/");
        const startEvent = auditResponse.data.events.find(
          (e) => e.event_type === "NEGOTIATION_STARTED"
        );
        
        if (startEvent && startEvent.payload.product_id) {
          const foundProduct = productsResponse.data.find(
            (p) => p.id === startEvent.payload.product_id
          );
          setProduct(foundProduct);
        }
      } catch (err) {
        console.error(err);
        setError(
          err.response?.data?.detail || 
          "Failed to load audit logs. Is backend running?"
        );
      } finally {
        setLoading(false);
      }
    }

    loadAuditTrail();
  }, [id]);

  // Toggle expanding JSON payload for an event
  const toggleExpandEvent = (index) => {
    setExpandedEvents((prev) => ({
      ...prev,
      [index]: !prev[index]
    }));
  };

  // Helper to color code actors
  const getActorBadgeStyles = (actor) => {
    switch (actor) {
      case "BUYER_AGENT":
        return "bg-blue-950/60 text-blue-400 border border-blue-900";
      case "POLICY_ENGINE":
        return "bg-green-950/60 text-green-400 border border-green-900";
      case "SYSTEM":
        return "bg-slate-900 text-slate-400 border border-slate-800";
      default:
        return "bg-purple-950/60 text-purple-400 border border-purple-900";
    }
  };

  // Helper to color code event types
  const getEventTypeStyles = (type) => {
    if (type.includes("ACCEPT")) return "text-green-400";
    if (type.includes("REJECT") || type.includes("VIOLATION")) return "text-red-400";
    return "text-white";
  };

  // --------------------------------------------------
  // Loading
  // --------------------------------------------------
  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-10 w-10 border-t-2 border-b-2 border-blue-500 mx-auto mb-4"></div>
          <p className="text-slate-400">Loading audit trail logs...</p>
        </div>
      </div>
    );
  }

  // --------------------------------------------------
  // Error
  // --------------------------------------------------
  if (error || !auditData) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center px-6">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 max-w-md text-center">
          <div className="text-red-500 text-5xl mb-4">⚠️</div>
          <h2 className="text-2xl font-bold mb-2">Audit Log Error</h2>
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

      <main className="max-w-4xl mx-auto px-6 py-12">
        
        {/* Page title */}
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 mb-8">
          <div>
            <h1 className="text-3xl font-bold">Negotiation Audit Trail</h1>
            <p className="text-slate-400 text-sm mt-1">Machine-to-machine event timeline and decision metrics.</p>
          </div>
          
          <div className="flex gap-3">
            <button
              onClick={() => navigate("/")}
              className="bg-slate-800 hover:bg-slate-750 text-white px-5 py-2.5 rounded-xl text-sm font-semibold transition border border-slate-750"
            >
              Back to Catalog
            </button>
          </div>
        </div>

        {/* Negotiation Overview Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 mb-8 shadow-xl">
          <h2 className="text-lg font-bold mb-4 text-slate-300">Negotiation Overview</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div>
              <span className="text-xs text-slate-500 block uppercase tracking-wider font-semibold">Product Name</span>
              <span className="font-semibold text-white mt-1 block">{product?.name || "Product"}</span>
              <span className="text-xs text-slate-400 mt-0.5 block">{product?.brand}</span>
            </div>
            <div>
              <span className="text-xs text-slate-500 block uppercase tracking-wider font-semibold">Session ID</span>
              <span className="font-mono text-xs text-white mt-2 block select-all bg-slate-950 px-2.5 py-1 rounded border border-slate-800 inline-block">{id}</span>
            </div>
            <div>
              <span className="text-xs text-slate-500 block uppercase tracking-wider font-semibold">Session Status</span>
              <span className={`inline-block mt-2 px-3 py-1 rounded-full text-xs font-semibold uppercase tracking-wider ${
                auditData.status === "ACCEPTED" 
                  ? "bg-green-950/60 text-green-400 border border-green-900"
                  : auditData.status === "REJECTED"
                  ? "bg-red-950/60 text-red-400 border border-red-900"
                  : "bg-blue-950/60 text-blue-400 border border-blue-900"
              }`}>
                {auditData.status}
              </span>
            </div>
          </div>
        </div>

        {/* Audit Timeline */}
        <div className="bg-slate-900 border border-slate-800 rounded-3xl overflow-hidden shadow-xl p-6 md:p-8">
          <h2 className="text-xl font-bold mb-8">Decision Engine Logs</h2>

          <div className="relative border-l border-slate-800 ml-4 pl-8 space-y-10">
            {auditData.events.map((event, index) => {
              const isExpanded = !!expandedEvents[index];
              const eventTime = new Date(event.created_at).toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit'
              });

              return (
                <div key={index} className="relative">
                  
                  {/* Timeline Dot Icon */}
                  <span className={`absolute -left-[45px] top-1 flex h-8 w-8 items-center justify-center rounded-full ring-4 ring-slate-900 ${
                    event.event_type.includes("ACCEPT")
                      ? "bg-green-950 border border-green-500 text-green-400"
                      : event.event_type.includes("REJECT")
                      ? "bg-red-950 border border-red-500 text-red-400"
                      : "bg-slate-800 border border-slate-700 text-slate-400"
                  }`}>
                    {index + 1}
                  </span>

                  {/* Event Details Card */}
                  <div className="bg-slate-950/60 border border-slate-850 hover:border-slate-800 rounded-2xl p-5 transition">
                    
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
                      
                      <div className="flex items-center gap-3">
                        <h3 className={`font-bold text-lg tracking-wide ${getEventTypeStyles(event.event_type)}`}>
                          {event.event_type}
                        </h3>
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${getActorBadgeStyles(event.actor)}`}>
                          {event.actor.replace("_", " ")}
                        </span>
                      </div>

                      <span className="text-xs text-slate-500 font-mono">
                        {eventTime}
                      </span>

                    </div>

                    {/* Quick description summary depending on event type */}
                    <div className="text-slate-300 text-sm mb-4">
                      {event.event_type === "NEGOTIATION_STARTED" && (
                        <p>Negotiation initiated with a starting price offer of <span className="font-bold text-white">₹{Number(event.payload.buyer_price).toFixed(2)}</span>.</p>
                      )}
                      {event.event_type === "INVENTORY_CHECK" && (
                        <p>Inventory level verification: requested quantity is <span className="font-bold text-white">{event.payload.requested_quantity}</span>, and available stock is <span className="font-bold text-white">{event.payload.available_quantity}</span>.</p>
                      )}
                      {event.event_type === "POLICY_EVALUATION" && (
                        <p>Merchant pricing rules evaluated: discount margin is <span className="font-bold text-white">{Number(event.payload.discount_percent).toFixed(1)}%</span> against required margin <span className="font-bold text-white">{Number(event.payload.margin_percent).toFixed(1)}%</span>.</p>
                      )}
                      {event.event_type === "BUYER_DECISION" && (
                        <p>Buyer agent response: submitted a decision of <span className="font-bold text-white">{event.payload.decision || `Counter-offer ₹${Number(event.payload.buyer_price).toFixed(2)}`}</span>.</p>
                      )}
                      {event.event_type === "NEGOTIATION_COUNTER" && (
                        <p>Merchant counter-offered <span className="font-bold text-white">₹{Number(event.payload.counter_price).toFixed(2)}</span> with reason: <span className="text-slate-400 italic">"{event.payload.reason}"</span>.</p>
                      )}
                      {event.event_type === "NEGOTIATION_ACCEPTED" && (
                        <p>Deal finalized and accepted at negotiated price <span className="font-bold text-green-400">₹{Number(event.payload.final_price).toFixed(2)}</span>.</p>
                      )}
                      {event.event_type === "NEGOTIATION_REJECTED" && (
                        <p>Negotiation terminated due to: <span className="text-red-400 font-semibold">{event.payload.reason}</span>.</p>
                      )}
                    </div>

                    {/* Expandable JSON Payload Details */}
                    <div>
                      <button
                        type="button"
                        onClick={() => toggleExpandEvent(index)}
                        className="text-xs font-semibold text-blue-400 hover:text-blue-300 flex items-center gap-1 focus:outline-none"
                      >
                        {isExpanded ? "▼ Hide raw transaction logs" : "▶ Show raw transaction logs"}
                      </button>

                      {isExpanded && (
                        <pre className="mt-3 bg-slate-900 border border-slate-800 rounded-xl p-4 text-xs font-mono text-slate-300 overflow-x-auto select-all max-h-60">
                          {JSON.stringify(event.payload, null, 2)}
                        </pre>
                      )}
                    </div>

                  </div>

                </div>
              );
            })}
          </div>

        </div>

      </main>
    </div>
  );
}
