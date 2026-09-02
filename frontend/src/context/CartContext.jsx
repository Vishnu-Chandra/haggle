import { createContext, useContext, useEffect, useState } from "react";

const CartContext = createContext();

const CART_STORAGE_KEY = "haggle_cart_items";

export function CartProvider({ children }) {
  const [cart, setCart] = useState(() => {
    try {
      const saved = localStorage.getItem(CART_STORAGE_KEY);
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(cart));
    } catch (e) {
      console.error("Failed to save cart to localStorage", e);
    }
  }, [cart]);

  function addToCart(product, quantity = 1, customPrice = null, negotiationId = null) {
    if (!product || !product.id) return;
    const qty = Math.max(1, parseInt(quantity, 10) || 1);
    const origPrice = parseFloat(product.price) || 0;
    const unitPrice =
      customPrice !== null && customPrice !== undefined
        ? parseFloat(customPrice)
        : origPrice;
    const isNegotiated =
      customPrice !== null &&
      customPrice !== undefined &&
      (unitPrice < origPrice || negotiationId !== null);

    setCart((prev) => {
      const existingIndex = prev.findIndex((item) => item.id === product.id);
      if (existingIndex > -1) {
        const updated = [...prev];
        updated[existingIndex] = {
          ...updated[existingIndex],
          price: unitPrice,
          originalPrice: origPrice,
          quantity: customPrice !== null ? qty : updated[existingIndex].quantity + qty,
          isNegotiated: isNegotiated || updated[existingIndex].isNegotiated,
          negotiationId: negotiationId || updated[existingIndex].negotiationId,
        };
        return updated;
      }
      return [
        ...prev,
        {
          id: product.id,
          name: product.name,
          price: unitPrice,
          originalPrice: origPrice,
          brand: product.brand || "",
          category: product.category || "",
          description: product.description || "",
          quantity: qty,
          isNegotiated,
          negotiationId,
        },
      ];
    });
  }

  function addBundleToCart(bundle, quantity = 1) {
    if (!bundle || !bundle.id) return;
    const qty = Math.max(1, parseInt(quantity, 10) || 1);
    const bundlePrice = parseFloat(bundle.bundle_price) || 0;
    const origPrice = parseFloat(bundle.original_price) || 0;

    setCart((prev) => {
      const existingIndex = prev.findIndex((item) => item.id === bundle.id && item.type === "BUNDLE");
      if (existingIndex > -1) {
        const updated = [...prev];
        updated[existingIndex] = {
          ...updated[existingIndex],
          quantity: updated[existingIndex].quantity + qty,
        };
        return updated;
      }
      return [
        ...prev,
        {
          id: bundle.id,
          type: "BUNDLE",
          name: bundle.name,
          price: bundlePrice,
          originalPrice: origPrice,
          bundleType: bundle.bundle_type || "SAME_MERCHANT",
          products: bundle.products || [],
          discountPercent: bundle.discount_percent,
          savings: bundle.savings,
          quantity: qty,
          isNegotiated: false,
        },
      ];
    });
  }

  function removeFromCart(productId) {
    setCart((prev) => prev.filter((item) => item.id !== productId));
  }

  function updateQuantity(productId, quantity) {
    const qty = parseInt(quantity, 10);
    if (qty <= 0) {
      removeFromCart(productId);
      return;
    }
    setCart((prev) =>
      prev.map((item) =>
        item.id === productId ? { ...item, quantity: qty } : item
      )
    );
  }

  function clearCart() {
    setCart([]);
  }

  const cartCount = cart.reduce((total, item) => total + item.quantity, 0);
  const cartTotal = cart.reduce(
    (total, item) => total + item.price * item.quantity,
    0
  );

  return (
    <CartContext.Provider
      value={{
        cart,
        addToCart,
        addBundleToCart,
        removeFromCart,
        updateQuantity,
        clearCart,
        cartCount,
        cartTotal,
      }}
    >
      {children}
    </CartContext.Provider>
  );
}

export function useCart() {
  const context = useContext(CartContext);
  if (!context) {
    throw new Error("useCart must be used within a CartProvider");
  }
  return context;
}
