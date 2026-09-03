import { useState } from "react";
import { useLocation, useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function Login({ initialMode = "login" }) {
  const [mode, setMode] = useState(initialMode); // "login" | "register"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  // Redirect destination after successful authentication
  const destination = location.state?.from?.pathname || "/";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    if (!email.trim() || !password) {
      setError("Please provide both email and password.");
      return;
    }

    if (password.length < 6) {
      setError("Password must be at least 6 characters long.");
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "login") {
        const user = await login(email, password);
        // Smart redirect: Admin to /admin, Customer to destination/storefront
        if (!location.state?.from && user?.role === "COMMERCE_ADMIN") {
          navigate("/admin", { replace: true });
        } else {
          navigate(destination, { replace: true });
        }
      } else {
        // Public registration: strictly registers as CUSTOMER
        await register(email, password);
        navigate(destination, { replace: true });
      }
    } catch (err) {
      // Convert backend errors into safe, human-readable messages without exposing stack traces
      let msg = "Authentication failed. Please check your credentials.";
      if (err.response?.data?.detail) {
        const detail = err.response.data.detail;
        if (typeof detail === "string") {
          msg = detail;
        } else if (Array.isArray(detail)) {
          msg = detail.map((d) => d.msg || d.message).join(", ");
        }
      } else if (err.message) {
        msg = err.message;
      }
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  // Local demo shortcuts (strictly disabled in production)
  const isDev = Boolean(import.meta.env.DEV);

  const fillDemo = (demoEmail, demoPass = "password123") => {
    setEmail(demoEmail);
    setPassword(demoPass);
    setError("");
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col justify-center items-center px-4 py-12">
      {/* Brand Header */}
      <div className="text-center mb-8">
        <Link
          to="/"
          className="text-3xl font-black tracking-wider bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent inline-block mb-2"
        >
          HAGGLE
        </Link>
        <p className="text-sm text-slate-400">Autonomous Multi-Merchant Commerce & Real-Time Negotiation</p>
      </div>

      {/* Auth Card */}
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-8 backdrop-blur-sm">
        {/* Tab Toggle */}
        <div className="flex rounded-xl bg-slate-950 p-1 border border-slate-800 mb-6">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError("");
            }}
            className={`flex-1 py-2 text-xs font-bold rounded-lg transition ${
              mode === "login"
                ? "bg-blue-600 text-white shadow-md"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError("");
            }}
            className={`flex-1 py-2 text-xs font-bold rounded-lg transition ${
              mode === "register"
                ? "bg-blue-600 text-white shadow-md"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Create Account
          </button>
        </div>

        <h2 className="text-xl font-bold mb-2 text-white">
          {mode === "login" ? "Welcome Back" : "Join Haggle"}
        </h2>
        <p className="text-xs text-slate-400 mb-6">
          {mode === "login"
            ? "Sign in to access real-time negotiations, order history, and personal savings."
            : "Create a shopper account to negotiate prices, save items, and earn bundle discounts."}
        </p>

        {/* Error Alert */}
        {error && (
          <div className="mb-5 p-3 rounded-xl bg-rose-950/80 border border-rose-800/80 text-rose-300 text-xs font-medium flex items-center gap-2">
            <span>⚠️</span>
            <span>{error}</span>
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Email Address</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
              className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500 transition"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              required
              minLength={6}
              className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500 transition"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full mt-2 py-3 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white rounded-xl text-sm font-bold shadow-lg transition duration-200 disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {submitting ? (
              <>
                <span className="inline-block animate-spin">🔄</span>
                <span>Authenticating...</span>
              </>
            ) : mode === "login" ? (
              "Sign In"
            ) : (
              "Create Customer Account"
            )}
          </button>
        </form>

        {/* Development Demo Shortcuts (dev mode only) */}
        {isDev && (
          <div className="mt-8 pt-6 border-t border-slate-800">
            <p className="text-[11px] uppercase tracking-wider font-bold text-slate-500 mb-3 flex items-center gap-1.5">
              <span>🛠️</span>
              <span>Local Dev Quick-Fill</span>
            </p>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => fillDemo("customer@haggle.dev", "password123")}
                className="px-3 py-2 bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700 rounded-xl text-xs font-semibold text-emerald-300 transition flex items-center justify-center gap-1.5"
              >
                <span>🛍️</span>
                <span>Customer</span>
              </button>
              <button
                type="button"
                onClick={() => fillDemo("admin@haggle.dev", "password123")}
                className="px-3 py-2 bg-slate-800/80 hover:bg-slate-700/80 border border-slate-700 rounded-xl text-xs font-semibold text-purple-300 transition flex items-center justify-center gap-1.5"
              >
                <span>⚡</span>
                <span>Admin</span>
              </button>
            </div>
          </div>
        )}

        <div className="mt-6 text-center">
          <Link to="/" className="text-xs text-slate-400 hover:text-slate-200 transition">
            ← Return to Storefront
          </Link>
        </div>
      </div>
    </div>
  );
}
