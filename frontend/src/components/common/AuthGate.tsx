import { useEffect } from "react";
import { Navigate, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { usersApi } from "../../api/users.api";
import { useAuthStore } from "../../store/auth.store";
import { LoadingScreen } from "./LoadingScreen";

export function AuthGate() {
  const setUser = useAuthStore((state) => state.setUser);
  const clearAuth = useAuthStore((state) => state.clearAuth);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["current-user"],
    queryFn: usersApi.current,
    retry: 0,
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
    refetchOnMount: false,
    refetchOnReconnect: false
  });

  useEffect(() => {
    if (data?.user) {
      setUser(data.user);
    }
  }, [data, setUser]);

  if (isLoading) {
    return <LoadingScreen label="Checking session" />;
  }

  if (isError) {
    clearAuth();
    return <Navigate to="/login" replace />;
  }

  return <Outlet />;
}
