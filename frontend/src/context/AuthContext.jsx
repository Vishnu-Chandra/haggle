import { createContext, useContext, useEffect, useState, useCallback } from "react";
import api from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem("haggle_token"));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // Authoritative identity refresh from /auth/me
  const refreshUser = useCallback(async () => {
    const currentToken = localStorage.getItem("haggle_token");
    if (!currentToken) {
      setUser(null);
      setToken(null);
      setLoading(false);
      return null;
    }

    try {
      const response = await api.get("/auth/me");
      const authoritativeUser = response.data;
      setUser(authoritativeUser);
      setToken(currentToken);
      return authoritativeUser;
    } catch (err) {
      // 401 / Invalid or expired token -> clear state
      localStorage.removeItem("haggle_token");
      localStorage.removeItem("haggle_user");
      setUser(null);
      setToken(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  // Initialize session on mount
  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  // Listen for unauthorized events from api interceptor
  useEffect(() => {
    const handleUnauthorized = () => {
      setUser(null);
      setToken(null);
    };
    window.addEventListener("haggle_unauthorized", handleUnauthorized);
    return () => window.removeEventListener("haggle_unauthorized", handleUnauthorized);
  }, []);

  // Login handler
  const login = async (email, password) => {
    const response = await api.post("/auth/login", {
      email: email.trim(),
      password,
    });

    const { access_token, user: loggedInUser } = response.data;
    localStorage.setItem("haggle_token", access_token);
    setToken(access_token);

    // Verify against /auth/me for authoritative profile
    try {
      const meRes = await api.get("/auth/me");
      setUser(meRes.data);
      return meRes.data;
    } catch {
      setUser(loggedInUser);
      return loggedInUser;
    }
  };

  // Registration handler (strictly registers as CUSTOMER)
  const register = async (email, password) => {
    const response = await api.post("/auth/register", {
      email: email.trim(),
      password,
    });

    // Auto-login after successful customer registration
    return await login(email, password);
  };

  // Logout handler
  const logout = () => {
    localStorage.removeItem("haggle_token");
    localStorage.removeItem("haggle_user");
    setToken(null);
    setUser(null);
  };

  const value = {
    token,
    user,
    isAuthenticated: Boolean(token && user),
    loading,
    login,
    register,
    logout,
    refreshUser,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
