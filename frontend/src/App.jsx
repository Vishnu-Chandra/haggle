import { Routes, Route } from "react-router-dom";

import Home from "./pages/Home";
import Negotiate from "./pages/Negotiate";
import Order from "./pages/Order";
import Audit from "./pages/Audit";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/negotiate/:id" element={<Negotiate />} />
      <Route path="/order/:id" element={<Order />} />
      <Route path="/audit/:id" element={<Audit />} />
    </Routes>
  );
}