import { lazy } from "react";
import { Route, Routes } from "react-router-dom";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const PullRequests = lazy(() => import("./pages/PullRequests"));
const PRDetail = lazy(() => import("./pages/PRDetail"));
const Repositories = lazy(() => import("./pages/Repositories"));
const AgentsMonitor = lazy(() => import("./pages/AgentsMonitor"));
const SecurityFindings = lazy(() => import("./pages/SecurityFindings"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Settings = lazy(() => import("./pages/Settings"));
const Login = lazy(() => import("./pages/Login"));

export const routes = {
  Login: <Login />,
  Protected: (
    <Routes>
      <Route path="/dashboard" element={<Dashboard />} />
      <Route path="/pull-requests" element={<PullRequests />} />
      <Route path="/pull-requests/:id" element={<PRDetail />} />
      <Route path="/repositories" element={<Repositories />} />
      <Route path="/agents" element={<AgentsMonitor />} />
      <Route path="/security" element={<SecurityFindings />} />
      <Route path="/analytics" element={<Analytics />} />
      <Route path="/settings" element={<Settings />} />
      <Route path="*" element={<Dashboard />} />
    </Routes>
  )
};
