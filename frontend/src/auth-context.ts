import { createContext, useContext } from "react";

export type User = {
  id: string;
  email?: string;
};

export type AuthContextType = {
  user: User | null;
  token: string | null;
  // True until the stored session has been read, so the login page is not
  // shown to a user who is already signed in.
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
};

export const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
};
