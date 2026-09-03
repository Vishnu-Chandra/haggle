import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function Unauthorized() {
  const { user, logout } = useAuth();

  const roleLabel =
    user?.role === "COMMERCE_ADMIN"
      ? "Admin"
      : "Customer";

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col justify-center items-center px-4 py-12">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-8 text-center backdrop-blur-sm">
        <div className="text-4xl mb-4">🛡️</div>
        <h1 className="text-2xl font-bold text-white mb-2">Access Restricted</h1>
        <p className="text-sm text-slate-400 mb-6">
          Your account is currently signed in as <span className="text-indigo-400 font-semibold">{user?.email || "User"}</span> (Role: <span className="text-blue-400 font-semibold">{roleLabel}</span>), which does not have permission to view this section.
        </p>

        <div className="space-y-3">
          <Link
            to="/"
            className="block w-full py-2.5 bg-blue-600 hover:bg-blue-500 text-white rounded-xl text-sm font-semibold transition shadow-md"
          >
            Return to Storefront
          </Link>
          <button
            type="button"
            onClick={() => {
              logout();
              window.location.href = "/login";
            }}
            className="block w-full py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white rounded-xl text-sm font-semibold transition border border-slate-700"
          >
            Sign in with Another Account
          </button>
        </div>
      </div>
    </div>
  );
}
