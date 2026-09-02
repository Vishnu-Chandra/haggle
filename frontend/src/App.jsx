import { Routes, Route } from "react-router-dom";

import Home from "./pages/Home";
import ProductDetails from "./pages/ProductDetails";
import Cart from "./pages/Cart";
import Negotiate from "./pages/Negotiate";
import Order from "./pages/Order";
import Audit from "./pages/Audit";
import MerchantDashboard from "./pages/MerchantDashboard";
import BundleDetails from "./pages/BundleDetails";
import MySavings from "./pages/MySavings";
import { CartProvider } from "./context/CartContext";

export default function App() {
  return (
    <CartProvider>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/products/:productId" element={<ProductDetails />} />
        <Route path="/product/:productId" element={<ProductDetails />} />
        <Route path="/bundles/:bundleId" element={<BundleDetails />} />
        <Route path="/savings" element={<MySavings />} />
        <Route path="/cart" element={<Cart />} />
        <Route path="/negotiate/:id" element={<Negotiate />} />
        <Route path="/order/:id" element={<Order />} />
        <Route path="/audit/:id" element={<Audit />} />
        <Route path="/merchant/dashboard" element={<MerchantDashboard />} />
        <Route path="/merchant" element={<MerchantDashboard />} />
      </Routes>
    </CartProvider>
  );
}