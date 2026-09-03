import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';

export default function Navbar() {
  const { user, isAuthenticated, logout } = useAuth();
  const { cartCount } = useCart();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/', { replace: true });
  };

  const getRoleBadge = (role) => {
    if (role === 'COMMERCE_ADMIN') {
      return (
        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-purple-900/70 text-purple-300 border border-purple-700/60">
          Admin
        </span>
      );
    }
    return (
      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-900/70 text-emerald-300 border border-emerald-700/60">
        Customer
      </span>
    );
  };

  return (
    <nav className="bg-slate-900 border-b border-slate-800 text-white shadow-md sticky top-0 z-30">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Brand & Left Navigation */}
          <div className="flex items-center gap-8">
            <Link
              to="/"
              className="text-xl font-black tracking-wider bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent"
            >
              HAGGLE
            </Link>
            <div className="flex items-center space-x-2">
              <Link
                to="/"
                className="hover:bg-slate-800 text-slate-300 hover:text-white px-3 py-1.5 rounded-xl text-xs font-semibold transition"
              >
                Storefront
              </Link>
              <Link
                to="/savings"
                className="bg-emerald-950/60 hover:bg-emerald-900/80 text-emerald-400 border border-emerald-800/80 px-3 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-1.5"
              >
                <span>💰</span>
                <span>My Savings</span>
              </Link>
            </div>
          </div>

          {/* Right Navigation & Auth State */}
          <div className="flex items-center gap-3">
            <Link
              to="/cart"
              className="bg-slate-800 hover:bg-slate-700 text-slate-200 px-3 py-1.5 rounded-xl text-xs font-semibold transition flex items-center gap-1.5"
            >
              <span>🛒 Cart</span>
              {cartCount > 0 && (
                <span className="bg-blue-600 text-white text-[10px] font-bold px-1.5 py-0.2 rounded-full">
                  {cartCount}
                </span>
              )}
            </Link>

            {isAuthenticated ? (
              <>
                {user?.role === 'COMMERCE_ADMIN' && (
                  <Link
                    to="/admin"
                    className="bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white px-3 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-1.5 shadow"
                  >
                    <span>⚡</span>
                    <span>Admin Command Center</span>
                  </Link>
                )}

                {/* User Identity & Role Badge */}
                <div className="hidden sm:flex items-center gap-2 pl-2 border-l border-slate-800">
                  <span className="text-xs text-slate-300 max-w-[140px] truncate" title={user?.email}>
                    {user?.email}
                  </span>
                  {getRoleBadge(user?.role)}
                </div>

                {/* Log Out */}
                <button
                  type="button"
                  onClick={handleLogout}
                  className="bg-slate-800 hover:bg-rose-950/50 hover:text-rose-300 hover:border-rose-800/60 border border-slate-700 text-slate-300 px-3 py-1.5 rounded-xl text-xs font-semibold transition flex items-center gap-1"
                >
                  Log Out
                </button>
              </>
            ) : (
              <>
                <Link
                  to="/login"
                  className="bg-slate-800 hover:bg-slate-700 text-slate-200 px-3 py-1.5 rounded-xl text-xs font-semibold transition"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  className="bg-blue-600 hover:bg-blue-500 text-white px-3 py-1.5 rounded-xl text-xs font-bold transition"
                >
                  Register
                </Link>
              </>
            )}
          </div>
        </div>
      </div>
    </nav>
  );
}

