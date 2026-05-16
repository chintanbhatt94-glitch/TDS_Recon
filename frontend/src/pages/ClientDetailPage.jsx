import { useState, useMemo, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { AgGridReact } from 'ag-grid-react';
import 'ag-grid-community/styles/ag-grid.css';
import 'ag-grid-community/styles/ag-theme-quartz.css';
import {
  ArrowLeft, Upload, Play, FileText, AlertCircle, CheckCircle2,
  Info, AlertTriangle, XCircle, Loader2,
} from 'lucide-react';
import { clients, imports, tdsEntries, recon } from '../services/api';

const fmtINR = (n) =>
  n == null
    ? '-'
    : new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 }).format(n);

const SeverityIcon = ({ severity }) => {
  const map = {
    info: <Info className="w-4 h-4 text-sky-600" />,
    warning: <AlertTriangle className="w-4 h-4 text-amber-600" />,
    error: <AlertCircle className="w-4 h-4 text-orange-600" />,
    critical: <XCircle className="w-4 h-4 text-red-600" />,
  };
  return map[severity] || null;
};

export default function ClientDetailPage() {
  const { id } = useParams();
  const clientId = Number(id);
  const qc = useQueryClient();
  const fileRef = useRef(null);
  const [filter, setFilter] = useState({ fy: '2025-26', quarter: '' });
  const [activeRunId, setActiveRunId] = useState(null);
  const [severityFilter, setSeverityFilter] = useState('');

  const { data: client } = useQuery({
    queryKey: ['client', clientId],
    queryFn: () => clients.get(clientId),
  });

  const { data: importList = [] } = useQuery({
    queryKey: ['imports', clientId],
    queryFn: () => imports.list(clientId),
  });

  const { data: entries = [] } = useQuery({
    queryKey: ['entries', clientId, filter],
    queryFn: () =>
      tdsEntries.list(clientId, {
        fy: filter.fy || undefined,
        quarter: filter.quarter || undefined,
      }),
  });

  const { data: findings = [] } = useQuery({
    queryKey: ['findings', activeRunId, severityFilter],
    queryFn: () =>
      recon.findings(activeRunId, {
        severity: severityFilter || undefined,
        only_open: true,
      }),
    enabled: !!activeRunId,
  });

  const uploadMut = useMutation({
    mutationFn: (file) => imports.upload(clientId, file),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['imports', clientId] });
      qc.invalidateQueries({ queryKey: ['entries', clientId] });
      if (fileRef.current) fileRef.current.value = '';
    },
  });

  const reconMut = useMutation({
    mutationFn: () =>
      recon.run({
        client_id: clientId,
        fy: filter.fy,
        quarter: filter.quarter || null,
      }),
    onSuccess: (run) => {
      setActiveRunId(run.id);
      qc.invalidateQueries({ queryKey: ['findings'] });
    },
  });

  const resolveMut = useMutation({
    mutationFn: ({ findingId, note }) => recon.resolve(findingId, note),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['findings'] }),
  });

  const columnDefs = useMemo(
    () => [
      { headerName: 'Date', field: 'voucher_date', width: 110 },
      { headerName: 'Voucher', field: 'voucher_no', width: 120 },
      { headerName: 'Party', field: 'party_name', flex: 1, minWidth: 180 },
      { headerName: 'PAN', field: 'party_pan', width: 120 },
      { headerName: 'Section', field: 'section_code', width: 100 },
      {
        headerName: 'Gross',
        field: 'gross_amount',
        width: 130,
        type: 'rightAligned',
        valueFormatter: (p) => fmtINR(p.value),
      },
      {
        headerName: 'TDS',
        field: 'tds_amount',
        width: 120,
        type: 'rightAligned',
        valueFormatter: (p) => fmtINR(p.value),
      },
      {
        headerName: 'Rate %',
        field: 'rate_applied',
        width: 90,
        type: 'rightAligned',
        valueFormatter: (p) => (p.value == null ? '-' : Number(p.value).toFixed(2)),
      },
      { headerName: 'Qtr', field: 'quarter', width: 70 },
    ],
    []
  );

  const handleUpload = (e) => {
    const file = e.target.files?.[0];
    if (file) uploadMut.mutate(file);
  };

  if (!client) {
    return (
      <div className="flex items-center justify-center py-20 text-slate-500">
        <Loader2 className="w-5 h-5 animate-spin mr-2" /> Loading client...
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-6 py-8 space-y-6">
      <div>
        <Link
          to="/clients"
          className="inline-flex items-center text-sm text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="w-4 h-4 mr-1" /> Back to clients
        </Link>
        <div className="mt-2 flex items-start justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">{client.name}</h1>
            <div className="mt-1 text-sm text-slate-500 flex gap-4">
              <span>TAN: <code className="text-slate-700">{client.tan}</code></span>
              {client.pan && (
                <span>PAN: <code className="text-slate-700">{client.pan}</code></span>
              )}
              {client.deductor_type && (
                <span className="capitalize">Type: {client.deductor_type.replaceAll('_', ' ')}</span>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Upload + Recon controls */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="flex items-center gap-2 text-slate-700 font-medium mb-3">
            <Upload className="w-4 h-4" /> Import Tally export
          </div>
          <input
            ref={fileRef}
            type="file"
            accept=".xml,.xlsx,.xls,.csv"
            onChange={handleUpload}
            className="block w-full text-sm text-slate-600
                       file:mr-3 file:py-2 file:px-3 file:rounded-lg
                       file:border-0 file:text-sm file:font-medium
                       file:bg-indigo-50 file:text-indigo-700
                       hover:file:bg-indigo-100"
          />
          {uploadMut.isPending && (
            <p className="mt-2 text-xs text-slate-500 inline-flex items-center">
              <Loader2 className="w-3 h-3 mr-1 animate-spin" /> Uploading & parsing...
            </p>
          )}
          {uploadMut.isError && (
            <p className="mt-2 text-xs text-red-600">
              {uploadMut.error?.response?.data?.detail || 'Upload failed'}
            </p>
          )}
          {uploadMut.isSuccess && (
            <p className="mt-2 text-xs text-emerald-700 inline-flex items-center">
              <CheckCircle2 className="w-3 h-3 mr-1" /> Imported {uploadMut.data.row_count_inserted} entries
            </p>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="flex items-center gap-2 text-slate-700 font-medium mb-3">
            <Play className="w-4 h-4" /> Run reconciliation
          </div>
          <div className="flex gap-2 mb-3">
            <select
              value={filter.fy}
              onChange={(e) => setFilter({ ...filter, fy: e.target.value })}
              className="flex-1 px-2 py-1.5 text-sm border border-slate-300 rounded-lg"
            >
              <option value="2025-26">FY 2025-26</option>
              <option value="2024-25">FY 2024-25</option>
            </select>
            <select
              value={filter.quarter}
              onChange={(e) => setFilter({ ...filter, quarter: e.target.value })}
              className="flex-1 px-2 py-1.5 text-sm border border-slate-300 rounded-lg"
            >
              <option value="">All quarters</option>
              <option value="Q1">Q1</option>
              <option value="Q2">Q2</option>
              <option value="Q3">Q3</option>
              <option value="Q4">Q4</option>
            </select>
          </div>
          <button
            onClick={() => reconMut.mutate()}
            disabled={reconMut.isPending}
            className="w-full px-3 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-60 inline-flex items-center justify-center"
          >
            {reconMut.isPending ? (
              <>
                <Loader2 className="w-4 h-4 mr-1 animate-spin" /> Running...
              </>
            ) : (
              'Run reconciliation'
            )}
          </button>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="flex items-center gap-2 text-slate-700 font-medium mb-3">
            <FileText className="w-4 h-4" /> Recent imports
          </div>
          <div className="space-y-2 max-h-32 overflow-y-auto">
            {importList.length === 0 && (
              <p className="text-xs text-slate-500">No imports yet.</p>
            )}
            {importList.slice(0, 5).map((b) => (
              <div
                key={b.id}
                className="text-xs flex justify-between items-center border-b border-slate-100 pb-1"
              >
                <span className="truncate max-w-[60%]">{b.original_filename}</span>
                <span className="text-slate-500">{b.row_count_inserted} rows</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recon summary + findings */}
      {activeRunId && (
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">
                Recon findings (run #{activeRunId})
              </h2>
              {reconMut.data?.summary?.by_severity && (
                <div className="mt-1 flex gap-3 text-xs text-slate-600">
                  {Object.entries(reconMut.data.summary.by_severity).map(([sev, cnt]) => (
                    <span key={sev} className="inline-flex items-center gap-1">
                      <SeverityIcon severity={sev} /> {sev}: <b>{cnt}</b>
                    </span>
                  ))}
                </div>
              )}
            </div>
            <select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="px-2 py-1.5 text-sm border border-slate-300 rounded-lg"
            >
              <option value="">All severities</option>
              <option value="critical">Critical</option>
              <option value="error">Error</option>
              <option value="warning">Warning</option>
              <option value="info">Info</option>
            </select>
          </div>

          {findings.length === 0 ? (
            <p className="text-sm text-slate-500 text-center py-6">
              No open findings for the selected severity.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="text-left px-3 py-2">Severity</th>
                    <th className="text-left px-3 py-2">Code</th>
                    <th className="text-left px-3 py-2">Message</th>
                    <th className="text-right px-3 py-2">Suggested ₹</th>
                    <th className="px-3 py-2"></th>
                  </tr>
                </thead>
                <tbody>
                  {findings.map((f) => (
                    <tr key={f.id} className="border-t border-slate-100">
                      <td className="px-3 py-2">
                        <span className="inline-flex items-center gap-1 capitalize">
                          <SeverityIcon severity={f.severity} /> {f.severity}
                        </span>
                      </td>
                      <td className="px-3 py-2 font-mono text-xs text-slate-700">
                        {f.code}
                      </td>
                      <td className="px-3 py-2 text-slate-700">{f.message}</td>
                      <td className="px-3 py-2 text-right">
                        {fmtINR(f.suggested_amount)}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          onClick={() =>
                            resolveMut.mutate({ findingId: f.id, note: 'Resolved' })
                          }
                          className="text-xs text-indigo-600 hover:text-indigo-800"
                        >
                          Resolve
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* TDS entries grid */}
      <div className="bg-white rounded-xl border border-slate-200 p-5">
        <h2 className="text-lg font-semibold text-slate-900 mb-3">
          TDS entries ({entries.length})
        </h2>
        <div className="ag-theme-quartz" style={{ height: 480, width: '100%' }}>
          <AgGridReact
            rowData={entries}
            columnDefs={columnDefs}
            pagination={true}
            paginationPageSize={20}
            defaultColDef={{ sortable: true, filter: true, resizable: true }}
          />
        </div>
      </div>
    </div>
  );
}
