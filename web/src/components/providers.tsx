"use client";

import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useState, type ReactNode } from "react";
import { api, type User } from "@/lib/api";

const AuthContext = createContext<{ user: User | null; loading: boolean; refetch: () => void; logout: () => Promise<void> }>({
  user: null,
  loading: true,
  refetch: () => {},
  logout: async () => {},
});

function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const { data, isLoading, refetch } = useQuery({
    queryKey: ["me"],
    queryFn: () => api<User>("/api/auth/me").catch(() => null),
    staleTime: 5 * 60_000,
  });
  const logout = async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    qc.setQueryData(["me"], null);
    qc.removeQueries({ queryKey: ["conversations"] });
  };
  return (
    <AuthContext.Provider value={{ user: data ?? null, loading: isLoading, refetch: () => void refetch(), logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } }));
  return (
    <QueryClientProvider client={client}>
      <AuthProvider>{children}</AuthProvider>
    </QueryClientProvider>
  );
}
