import { Routes, Route, Navigate, useLocation } from "react-router-dom";

import Home from "./pages/Home";
import ProductDetails from "./pages/ProductDetails";
import Cart from "./pages/Cart";
import Negotiate from "./pages/Negotiate";
import Order from "./pages/Order";
import Audit from "./pages/Audit";
import MerchantDashboard from "./pages/MerchantDashboard";
import AdminDashboard from "./pages/AdminDashboard";
import BundleDetails from "./pages/BundleDetails";
import MySavings from "./pages/MySavings";
import Login from "./pages/Login";
import Unauthorized from "./pages/Unauthorized";
import { CartProvider } from "./context/CartContext";
import { AuthProvider, useAuth } from "./context/AuthContext";

// ============================================================
// ROUTE GUARDS (Frontend UX Convenience Only; Backend is Authoritative)
// ============================================================

function RequireAuth({ children }) {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center">
        <div className="text-slate-400 text-sm flex items-center gap-2">
          <span className="inline-block animate-spin">🔄</span>
          <span>Verifying session...</span>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return children;
}

function RequireRole({ allowedRoles, children }) {
  const { isAuthenticated, user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center">
        <div className="text-slate-400 text-sm flex items-center gap-2">
          <span className="inline-block animate-spin">🔄</span>
          <span>Verifying permissions...</span>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (!allowedRoles.includes(user?.role)) {
    return <Navigate to="/unauthorized" replace />;
  }

  return children;
}

// ============================================================
// APP ROOT
// ============================================================

export default function App() {
  return (
    <AuthProvider>
      <CartProvider>
        <Routes>
          {/* Public Storefront & Catalog */}
          <Route path="/" element={<Home />} />
          <Route path="/products/:productId" element={<ProductDetails />} />
          <Route path="/product/:productId" element={<ProductDetails />} />
          <Route path="/bundles/:bundleId" element={<BundleDetails />} />
          <Route path="/cart" element={<Cart />} />

          {/* Authentication Routes */}
          <Route path="/login" element={<Login initialMode="login" />} />
          <Route path="/register" element={<Login initialMode="register" />} />
          <Route path="/unauthorized" element={<Unauthorized />} />

          {/* Authenticated Customer & Order Routes */}
          <Route
            path="/savings"
            element={
              <RequireAuth>
                <MySavings />
              </RequireAuth>
            }
          />
          <Route
            path="/negotiate/:id"
            element={
              <RequireAuth>
                <Negotiate />
              </RequireAuth>
            }
          />
          <Route
            path="/order/:id"
            element={
              <RequireAuth>
                <Order />
              </RequireAuth>
            }
          />
          <Route
            path="/audit/:id"
            element={
              <RequireAuth>
                <Audit />
              </RequireAuth>
            }
          />

          {/* Role-Restricted Merchant & Admin Dashboard */}
          <Route
            path="/merchant/dashboard"
            element={
              <RequireRole allowedRoles={["MERCHANT_USER", "COMMERCE_ADMIN"]}>
                <MerchantDashboard />
              </RequireRole>
            }
          />
          <Route
            path="/merchant"
            element={
              <RequireRole allowedRoles={["MERCHANT_USER", "COMMERCE_ADMIN"]}>
                <MerchantDashboard />
              </RequireRole>
            }
          />

          {/* Exclusive Commerce Admin Routes - Commerce Command Center */}
          <Route
            path="/admin"
            element={
              <RequireRole allowedRoles={["COMMERCE_ADMIN"]}>
                <MerchantDashboard />
              </RequireRole>
            }
          />
          <Route
            path="/admin/dashboard"
            element={
              <RequireRole allowedRoles={["COMMERCE_ADMIN"]}>
                <MerchantDashboard />
              </RequireRole>
            }
          />
        </Routes>
      </CartProvider>
    </AuthProvider>
  );
}