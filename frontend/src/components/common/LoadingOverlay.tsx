import { useEffect, useState } from "react";
import { useIsFetching } from "@tanstack/react-query";
import { useLocation } from "react-router-dom";

export function LoadingOverlay() {
  const isFetching = useIsFetching();
  const fetching = Boolean(isFetching);
  const location = useLocation();
  const [routeChanging, setRouteChanging] = useState(false);
  const [visible, setVisible] = useState(false);

  // show a route transition indicator when pathname changes
  useEffect(() => {
    // when path changes, show overlay for a short graceful period
    setRouteChanging(true);
    setVisible(true);
    const minDuration = 300; // ms
    const t = setTimeout(() => {
      setRouteChanging(false);
      if (!fetching) setVisible(false);
    }, minDuration);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.pathname]);

  // show/hide based on fetching state, but keep minimal flicker handling
  useEffect(() => {
    if (fetching) {
      setVisible(true);
      return;
    }
    if (routeChanging) return;
    // keep visible a bit longer for smoothness
    const t = setTimeout(() => setVisible(false), 200);
    return () => clearTimeout(t);
  }, [fetching, routeChanging]);

  if (!visible) return null;

  return (
    <div className="fixed inset-0 z-50 pointer-events-none">
      {/* subtle top progress bar */}
      <div className="absolute left-0 top-0 w-full">
        <div className="h-1 bg-accent/30 animate-progress" />
      </div>

      {/* centered animated panel */}
      <div className="flex h-full w-full items-center justify-center">
        <div className="pointer-events-auto rounded-lg bg-surface/90 border border-border p-4 backdrop-blur-md shadow-lg flex items-center gap-3">
          <svg className="h-8 w-8 animate-spin text-accent" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
            <circle cx="12" cy="12" r="10" stroke="rgba(255,255,255,0.06)" strokeWidth="4" />
            <path d="M22 12a10 10 0 00-10-10" stroke="url(#g)" strokeWidth="4" strokeLinecap="round" />
            <defs>
              <linearGradient id="g" x1="0" x2="1">
                <stop offset="0%" stopColor="#00e5a0" />
                <stop offset="100%" stopColor="#3d8ef8" />
              </linearGradient>
            </defs>
          </svg>
          <div>
            <div className="text-sm font-medium">Loading</div>
            <div className="text-xs text-text-dim">Please wait — fetching data</div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default LoadingOverlay;
