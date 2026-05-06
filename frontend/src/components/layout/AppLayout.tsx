import { Outlet } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import { useWebSocket } from "../../hooks/useWebSocket";
import LoadingOverlay from "../common/LoadingOverlay";

export function AppLayout() {
  useWebSocket();

  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <div className="flex flex-1 flex-col">
        <Topbar />
        <LoadingOverlay />
        <main className="flex-1 px-6 py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
