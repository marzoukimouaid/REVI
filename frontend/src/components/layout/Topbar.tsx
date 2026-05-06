import { Input } from "../ui/Input";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { usePullRequests } from "../../hooks/usePullRequests";
import { formatRelative } from "../../utils/date.utils";
import { authApi } from "../../api/auth.api";
import { useAuthStore } from "../../store/auth.store";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";

export function Topbar() {
  const { data } = usePullRequests();
  const clearAuth = useAuthStore((state) => state.clearAuth);
  const user = useAuthStore((state) => state.user);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const lastScan = data?.items?.[0]?.updatedAt
    ? formatRelative(data.items[0].updatedAt)
    : "No scans yet";

  const handleLogout = async () => {
    try {
      await authApi.logout();
    } finally {
      clearAuth();
      // clear react-query cache related to auth and navigate to login
      try {
        queryClient.removeQueries(["current-user"]);
      } catch (_) {}
      navigate("/login", { replace: true });
    }
  };

  return (
    <header className="sticky top-0 z-10 flex h-14 items-center justify-between border-b border-border bg-surface/80 px-6 backdrop-blur">
      <div>
        <p className="text-sm text-text-muted">Pull Request Intelligence</p>
        <p className="text-xs text-text-dim">Last scan: {lastScan}</p>
      </div>
      <div className="flex items-center gap-3">
        <Input placeholder="Search PRs, repos, agents" className="w-64" />
        <Badge tone="green">AI Online</Badge>
        <span className="text-xs text-text-dim">{user?.username ?? ""}</span>
        <Button variant="ghost" size="sm">
          Notifications
        </Button>
        <Button variant="outline" size="sm" onClick={handleLogout}>
          Logout
        </Button>
      </div>
    </header>
  );
}
