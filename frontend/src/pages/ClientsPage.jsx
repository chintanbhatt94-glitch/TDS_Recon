import React, { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { clients as clientsApi } from "../services/api";

const DEDUCTOR_TYPES = [
  ["company", "Company"], ["firm", "Firm"], ["individual_huf", "Individual/HUF"],
  ["aop_boi", "AOP/BOI"], ["govt_central", "Govt — Central"], ["govt_state", "Govt — State"],
  ["local_authority", "Local Authority"], ["trust", "Trust"],
];

function NewClientForm({ onClose }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    name: "", tan: "", pan: "", deductor_type: "company",
    contact_person: "", email: "", phone: "",
  });
  const [err, setErr] = useState("");
  const mut = useMutation({
    mutationFn: (payload) => clientsApi.create(payload),
    onSuccess: () => { qc.invalidateQueries(["clients"]); onClose(); },
    onError: (e) => setErr(e?.response?.data?.detail || "Failed to create"),
  });

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <div className="fixed inset-0 bg-slate-900/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl w-full max-w-lg p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-slate-800 mb-4">Add new client</h2>
        <form onSubmit={(e) => { e.preventDefault(); mut.mutate(form); }} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2">
              <label className="text-xs font-medium text-slate-600">Client name *</label>
              <input required value={form.name} onChange={set("name")}
                className="mt-0.5 w-full border border-slate-300 rounded px-2 py-1.5 text-sm" />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">TAN *</label>
              <input required maxLength={10} placeholder="DELH12345A" value={form.tan}
                onChange={(e) => setForm({ ...form, tan: e.target.value.toUpperCase() })}
                className="mt-0.5 w-full border border-slate-300 rounded px-2 py-1.5 text-sm font-mono" />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">PAN *</label>
              <input required maxLength={10} placeholder="AAAAA1234A" value={form.pan}
                onChange={(e) => setForm({ ...form, pan: e.target.value.toUpperCase() })}
                className="mt-0.5 w-full border border-slate-300 rounded px-2 py-1.5 text-sm font-mono" />
            </div>
            <div className="col-span-2">
              <label className="text-xs font-medium text-slate-600">Deductor type *</label>
              <select value={form.deductor_type} onChange={set("deductor_type")}
                className="mt-0.5 w-full border border-slate-300 rounded px-2 py-1.5 text-sm">
                {DEDUCTOR_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Contact person</label>
              <input value={form.contact_person} onChange={set("contact_person")}
                className="mt-0.5 w-full border border-slate-300 rounded px-2 py-1.5 text-sm" />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Email</label>
              <input type="email" value={form.email} onChange={set("email")}
                className="mt-0.5 w-full border border-slate-300 rounded px-2 py-1.5 text-sm" />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Phone</label>
              <input value={form.phone} onChange={set("phone")}
                className="mt-0.5 w-full border border-slate-300 rounded px-2 py-1.5 text-sm" />
            </div>
          </div>
          {err && <div className="text-xs text-red-600">{err}</div>}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="px-3 py-1.5 text-sm text-slate-600 hover:underline">Cancel</button>
            <button type="submit" disabled={mut.isPending}
              className="bg-indigo-600 hover:bg-indigo-700 text-white text-sm px-4 py-1.5 rounded">
              {mut.isPending ? "Saving..." : "Add client"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function ClientsPage() {
  const [showNew, setShowNew] = useState(false);
  const { data: clients = [], isLoading } = useQuery({
    queryKey: ["clients"],
    queryFn: clientsApi.list,
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Clients</h1>
          <p className="text-sm text-slate-500">{clients.length} active</p>
        </div>
        <button onClick={() => setShowNew(true)}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium px-4 py-2 rounded-lg">
          + Add client
        </button>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        {isLoading ? (
          <div className="px-4 py-8 text-slate-500">Loading…</div>
        ) : clients.length === 0 ? (
          <div className="px-4 py-12 text-center">
            <p className="text-slate-500 mb-3">No clients yet.</p>
            <button onClick={() => setShowNew(true)} className="text-indigo-600 hover:underline text-sm">Add your first client</button>
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="text-left px-4 py-2 font-medium">Name</th>
                <th className="text-left px-4 py-2 font-medium">TAN</th>
                <th className="text-left px-4 py-2 font-medium">PAN</th>
                <th className="text-left px-4 py-2 font-medium">Type</th>
                <th className="text-left px-4 py-2 font-medium">Pending returns</th>
                <th className="text-left px-4 py-2 font-medium">Open findings</th>
                <th className="text-left px-4 py-2 font-medium">Score</th>
              </tr>
            </thead>
            <tbody>
              {clients.map((c) => (
                <tr key={c.id} className="border-t border-slate-100 hover:bg-slate-50">
                  <td className="px-4 py-2">
                    <Link to={`/clients/${c.id}`} className="font-medium text-indigo-700 hover:underline">{c.name}</Link>
                  </td>
                  <td className="px-4 py-2 font-mono text-xs">{c.tan}</td>
                  <td className="px-4 py-2 font-mono text-xs">{c.pan}</td>
                  <td className="px-4 py-2 capitalize">{c.deductor_type.replace("_", " ")}</td>
                  <td className="px-4 py-2">{c.pending_returns}</td>
                  <td className="px-4 py-2">
                    {c.open_findings > 0
                      ? <span className="text-rose-700 font-semibold">{c.open_findings}</span>
                      : <span className="text-emerald-600">0</span>}
                  </td>
                  <td className="px-4 py-2 font-semibold">{c.compliance_score}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {showNew && <NewClientForm onClose={() => setShowNew(false)} />}
    </div>
  );
}
