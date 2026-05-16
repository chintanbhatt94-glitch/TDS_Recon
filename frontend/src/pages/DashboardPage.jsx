import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { dashboard } from "../services/api";
import { Users, AlertTriangle, FileCheck2, Wallet, IndianRupee, TrendingUp } from "lucide-react";

const STATUS_CHIP = {
  not_started:        "bg-slate-200 text-slate-700",
  in_progress:        "bg-amber-100 text-amber-800",
  fvu_error:          "bg-orange-100 text-orange-800",
  filed:              "bg-blue-100 text-blue-800",
  accepted:           "bg-emerald-100 text-emerald-800",
  correction_pending: "bg-rose-100 text-rose-800",
  demand_notice:      "bg-red-200 text-red-900 font-semibold",
};

const STATUS_LABEL = {
  not_started: "Not started", in_progress: "In progress", fvu_error: "FVU error",
  filed: "Filed", accepted: "Accepted",
  correction_pending: "Correction pending", demand_notice: "Notice",
};

function KpiCard({ icon: Icon, label, value, accent }) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-sm text-slate-500">{label}</div>
          <div className="text-2xl font-bold text-slate-800 mt-1">{value}</div>
        </div>
        <div className={`p-2.5 rounded-lg ${accent}`}>
          <Icon size={20} className="text-white" />
        </div>
      </div>
    </div>
  );
}

const fmtINR = (n) => "₹ " + new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(n || 0);

function ComplianceBar({ score }) {
  const color = score >= 80 ? "bg-emerald-500" : score >= 50 ? "bg-amber-500" : "bg-red-500";
  return (
    <div className="flex items-center gap-2">
      <div className="w-20 bg-slate-200 rounded-full h-1.5 overflow-hidden">
        <div className={`${color} h-full`} style={{ width: `${score}%` }} />
      </div>
      <span className="text-xs text-slate-600 w-8">{score}</span>
    </div>
  );
}

export default function DashboardPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard"],
    queryFn: dashboard.get,
  });

  if (isLoading) return <div className="text-slate-500">Loading dashboard…</div>;
  if (error) return <div className="text-red-600">Failed to load dashboard</div>;

  const { kpi, clients } = data;

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Firm Dashboard</h1>
          <p className="text-sm text-slate-500">FY 2025-26 • Quarterly TDS compliance at a glance</p>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <KpiCard icon={Users}          label="Total clients"           value={kpi.total_clients}                  accent="bg-indigo-500" />
        <KpiCard icon={FileCheck2}     label="Pending returns"         value={kpi.pending_returns_this_quarter}   accent="bg-amber-500" />
        <KpiCard icon={AlertTriangle}  label="Critical findings"       value={kpi.open_critical_findings}         accent="bg-red-500" />
        <KpiCard icon={IndianRupee}    label="TDS deducted (FY)"       value={fmtINR(kpi.total_tds_deducted_fy)}  accent="bg-emerald-600" />
        <KpiCard icon={Wallet}         label="Challans deposited"      value={fmtINR(kpi.total_challans_deposited_fy)} accent="bg-blue-500" />
        <KpiCard icon={TrendingUp}     label="Unutilised balance"      value={fmtINR(kpi.unutilized_challan_balance)} accent="bg-slate-600" />
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
          <h2 className="font-semibold text-slate-800">Client compliance heatmap</h2>
          <Link to="/clients" className="text-sm text-indigo-600 hover:underline">Manage clients →</Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="text-left px-4 py-2 font-medium">Client</th>
                <th className="text-left px-4 py-2 font-medium">TAN</th>
                <th className="text-left px-3 py-2 font-medium">Q1</th>
                <th className="text-left px-3 py-2 font-medium">Q2</th>
                <th className="text-left px-3 py-2 font-medium">Q3</th>
                <th className="text-left px-3 py-2 font-medium">Q4</th>
                <th className="text-left px-3 py-2 font-medium">Findings</th>
                <th className="text-left px-3 py-2 font-medium">Score</th>
              </tr>
            </thead>
            <tbody>
              {clients.length === 0 && (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                  No active clients yet. <Link to="/clients" className="text-indigo-600 underline">Add one</Link>.
                </td></tr>
              )}
              {clients.map((c) => (
                <tr key={c.client_id} className="border-t border-slate-100 hover:bg-slate-50">
                  <td className="px-4 py-2">
                    <Link to={`/clients/${c.client_id}`} className="font-medium text-slate-800 hover:text-indigo-700">
                      {c.client_name}
                    </Link>
                  </td>
                  <td className="px-4 py-2 font-mono text-xs text-slate-600">{c.tan}</td>
                  {["q1_status", "q2_status", "q3_status", "q4_status"].map((k) => (
                    <td key={k} className="px-3 py-2">
                      <span className={`inline-block px-2 py-0.5 rounded text-xs ${STATUS_CHIP[c[k]] || STATUS_CHIP.not_started}`}>
                        {STATUS_LABEL[c[k]] || c[k]}
                      </span>
                    </td>
                  ))}
                  <td className="px-3 py-2">
                    {c.open_findings > 0 ? (
                      <span className="text-rose-700 font-semibold">{c.open_findings}</span>
                    ) : (
                      <span className="text-emerald-600">0</span>
                    )}
                  </td>
                  <td className="px-3 py-2"><ComplianceBar score={c.compliance_score} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
