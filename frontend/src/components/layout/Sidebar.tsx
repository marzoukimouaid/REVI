import { NavLink } from "react-router-dom";
import { cn } from "../../utils/cn";
import { Badge } from "../ui/Badge";
import { useAuthStore } from "../../store/auth.store";

const navSections = [
  {
    label: "Overview",
    items: [
      { label: "Dashboard", to: "/dashboard" },
      { label: "Pull Requests", to: "/pull-requests" },
      { label: "Repositories", to: "/repositories" }
    ]
  },
  {
    label: "AI System",
    items: [
      { label: "Agents", to: "/agents" },
      { label: "Security", to: "/security" }
    ]
  },
  {
    label: "Insights",
    items: [
      { label: "Analytics", to: "/analytics" }
    ]
  },
  {
    label: "Config",
    items: [
      { label: "Settings", to: "/settings" }
    ]
  }
];

export interface SidebarProps {
  collapsed?: boolean;
}

export function Sidebar({ collapsed }: SidebarProps) {
  const user = useAuthStore((state) => state.user);

  return (
    <aside
      className={cn(
        "flex h-full w-[220px] flex-col border-r border-border bg-surface px-4 py-6",
        collapsed && "w-[72px] px-3"
      )}
    >
      <div className="mb-8 flex items-center gap-2">
        <div className="h-10 w-10 rounded-card bg-accent/20" />
        {!collapsed && (
          <div>
            <p className="font-display text-lg">REVI</p>
            <p className="text-xs text-text-dim">AI PR Review</p>
          </div>
        )}
      </div>

      <nav className="flex-1 space-y-6 text-sm">
        {navSections.map((section) => (
          <div key={section.label}>
            {!collapsed && (
              <p className="mb-2 text-[11px] uppercase tracking-wider text-text-dim">
                {section.label}
              </p>
            )}
            <div className="space-y-1">
              {section.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center gap-2 rounded-btn px-3 py-2 transition",
                      isActive
                        ? "bg-surface-2 text-text"
                        : "text-text-muted hover:text-text"
                    )
                  }
                >
                  <span className="h-2 w-2 rounded-full bg-accent" />
                  {!collapsed && item.label}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      <div className="mt-auto flex items-center gap-3 rounded-card border border-border px-3 py-2">
        <div className="h-8 w-8 rounded-full bg-surface-2" />
        {!collapsed && (
          <div className="flex-1">
            <p className="text-sm">{user?.username ?? ""}</p>
            <Badge tone="green" className="mt-1">
              Connected
            </Badge>
          </div>
        )}
      </div>
    </aside>
  );
}
