import React from 'react';
import { Link } from 'react-router-dom';

export default function Navbar() {
  return (
    <nav className="bg-slate-900 border-b border-slate-800 text-white shadow-md sticky top-0 z-30">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          <div className="flex items-center gap-8">
            <Link to="/" className="text-xl font-black tracking-wider bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent">
              HAGGLE
            </Link>
            <div className="flex items-center space-x-2">
              <Link to="/" className="hover:bg-slate-800 text-slate-300 hover:text-white px-3 py-1.5 rounded-xl text-xs font-semibold transition">
                Storefront
              </Link>
              <Link to="/savings" className="bg-emerald-950/60 hover:bg-emerald-900/80 text-emerald-400 border border-emerald-800/80 px-3 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-1.5">
                <span>💰</span>
                <span>My Savings</span>
              </Link>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/cart" className="bg-slate-800 hover:bg-slate-700 text-slate-200 px-3 py-1.5 rounded-xl text-xs font-semibold transition">
              🛒 Cart
            </Link>
            <Link to="/merchant/dashboard" className="bg-blue-600 hover:bg-blue-500 text-white px-3 py-1.5 rounded-xl text-xs font-bold transition">
              Merchant Hub
            </Link>
          </div>
        </div>
      </div>
    </nav>
  );
}
