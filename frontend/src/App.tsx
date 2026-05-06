import { Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/layout/AppLayout";
import { LoadingScreen } from "./components/common/LoadingScreen";
import { AuthGate } from "./components/common/AuthGate";
import { routes } from "./routes";

export function App() {
  return (
    <Routes>
      <Route
        path="/login"
        element={
          <Suspense fallback={<LoadingScreen label="Loading login" />}>
            {routes.Login}
          </Suspense>
        }
      />
      <Route element={<AuthGate />}>
        <Route element={<AppLayout />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route
            path="*"
            element={
              <Suspense fallback={<LoadingScreen label="Loading view" />}>
                {routes.Protected}
              </Suspense>
            }
          />
        </Route>
      </Route>
    </Routes>
  );
}
