import React from 'react';
import { Link } from 'react-router-dom';

export default function Navbar() {
  return (
    <nav className="bg-slate-900 text-white shadow-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          <div className="flex items-center">
            <Link to="/" className="text-xl font-bold tracking-wider text-indigo-400">
              HAGGLE
            </Link>
            <div className="ml-10 flex items-baseline space-x-4">
              <Link to="/" className="hover:bg-slate-800 px-3 py-2 rounded-md text-sm font-medium">
                Home
              </Link>
            </div>
          </div>
        </div>
      </div>
    </nav>
  );
}
