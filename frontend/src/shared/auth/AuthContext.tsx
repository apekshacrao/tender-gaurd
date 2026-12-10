// Owner: Shared | Module: Frontend Auth
import React, { createContext, useContext, useEffect, useState } from "react";
import { apiClient } from "../api/client";
import type { TokenResponseDTO, UserDTO } from "../types/contracts";

interface AuthContextValue {
  user: UserDTO | null;
  token: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserDTO | null>(null);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("tg_access_token"));
  const [isLoading, setIsLoading] = useState<boolean>(false);

  useEffect(() => {
    if (!token) {
      setUser(null);
      return;
    }
    setIsLoading(true);
    apiClient
      .get<UserDTO>("/auth/me")
      .then((profile) => setUser(profile))
      .catch(() => {
        localStorage.removeItem("tg_access_token");
        setToken(null);
        setUser(null);
      })
      .finally(() => setIsLoading(false));
  }, [token]);

  const login = async (email: string, password: string) => {
    const res = await apiClient.post<TokenResponseDTO>("/auth/login", { email, password });
    localStorage.setItem("tg_access_token", res.access_token);
    setToken(res.access_token);
    setUser(res.user);
  };

  const logout = () => {
    localStorage.removeItem("tg_access_token");
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
