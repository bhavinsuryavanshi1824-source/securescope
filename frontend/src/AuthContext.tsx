import { createContext, useContext, useState, useEffect, type ReactNode } from "react";
import { supabase } from "./supabase";

type User = {
  id: string;
  email?: string;
  // other fields as needed
};

type AuthContextType = {
  user: User | null;
  token: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
};

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);

  // Load token from sessionStorage on mount
  useEffect(() => {
    const stored = sessionStorage.getItem("secureScopeToken");
    if (stored) setToken(stored);
  }, []);

  // When token changes, fetch current user via Supabase
  useEffect(() => {
    const fetchUser = async () => {
      if (!token) {
        setUser(null);
        return;
      }
      const { data, error } = await supabase.auth.getUser(token);
      if (error) {
        logout();
      } else if (data?.user) {
        setUser({ id: data.user.id, email: data.user.email ?? undefined });
      }
    };
    fetchUser();
  }, [token]);

  const login = async (email: string, password: string) => {
    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw new Error(error.message);
    const accessToken = data.session?.access_token;
    if (!accessToken) throw new Error("Login succeeded but no access token returned");
    setToken(accessToken);
    sessionStorage.setItem("secureScopeToken", accessToken);
  };

  const logout = () => {
    supabase.auth.signOut();
    setToken(null);
    setUser(null);
    sessionStorage.removeItem("secureScopeToken");
  };

  return (
    <AuthContext.Provider value={{ user, token, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
};
