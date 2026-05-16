import React from "react";
import { BrowserRouter, Routes, Route, Navigate, Link, useNavigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { auth } from "./services/api";
import LoginPage from "./pages/LoginPage";
import DashboardPage from "./pages/DashboardPage";
import ClientsPage from "./pages/ClientsPage";
import ClientDetailPage from "./pages/ClientDetailPage";

const queryClient = new QueryClient();

function PrivateLayout({ children }) {
  const user = auth.currentUser();
  const navigate = useNavigate();
  if (!user) return <Navigate to="/login" replace />;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <nav className="bg-white border-b border-slate-200 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-8">
          <Link to="/dashboard" className="text-xl font-bold text-indigo-700">
            TDS<span className="text-slate-700">Recon</span>
          </Link>
          <div className="flex gap-6 text-sm font-medium">
            <Link to="/dashboard" className="hover:text-indigo-700">Dashboard</Link>
            <Link to="/clients"   className="hover:text-indigo-700">Clients</Link>
          </div>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <span className="text-slate-500">{user.full_name} • {user.role}</span>
          <button
            onClick={() => { auth.logout(); navigate("/login"); }}
            className="text-red-600 hover:underline"
          >Logout</button>
        </div>
      </nav>
      <main className="px-6 py-6 max-w-7xl mx-auto">{children}</main>
    </div>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/dashboard" element={<PrivateLayout><DashboardPage /></PrivateLayout>} />
          <Route path="/clients"   element={<PrivateLayout><ClientsPage /></PrivateLayout>} />
          <Route path="/clients/:id" element={<PrivateLayout><ClientDetailPage /></PrivateLayout>} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
