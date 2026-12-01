import { useCallback, useEffect, useState } from 'react';
import { BarChart3, Code2, Database, FileText, ShieldCheck } from 'lucide-react';

interface ProfileCol {
  name: string;
  dtype: string;
  missing_count: number;
  missing_pct: number;
  unique_count: number;
  mean?: number;
  std?: number;
  iqr_outliers?: number;
}

interface Profile {
  row_count: number;
  column_count: number;
  duplicate_rows: number;
  columns: ProfileCol[];
  top_correlations: { col_a: string; col_b: string; pearson_r: number }[];
}

export default function App() {
  const [tab, setTab] = useState<'profile' | 'query' | 'report'>('profile');
  const [profile, setProfile] = useState<Profile | null>(null);
  const [question, setQuestion] = useState('average mrr by plan');
  const [sqlRes, setSqlRes] = useState<{ sql: string; duration_ms: number; columns: string[]; rows: Record<string, unknown>[] } | null>(null);
  const [pyRes, setPyRes] = useState<{ code: string; duration_ms: number; columns: string[]; rows: Record<string, unknown>[] } | null>(null);
  const [reportMd, setReportMd] = useState('');

  const load = useCallback(async () => {
    const [p, s, py, r] = await Promise.all([
      fetch('/api/v1/datasets/demo-saas/profile').then((x) => x.json()),
      fetch('/api/v1/nl2sql', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dataset_id: 'demo-saas', question }) }).then((x) => x.json()),
      fetch('/api/v1/nl2python', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dataset_id: 'demo-saas', question: 'find latency anomalies' }) }).then((x) => x.json()),
      fetch('/api/v1/datasets/demo-saas/report').then((x) => x.json()),
    ]);
    setProfile(p.profile);
    setSqlRes(s);
    setPyRes(py);
    setReportMd(r.markdown);
  }, [question]);

  useEffect(() => { void load(); }, [load]);

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark"><BarChart3 size={19} /></div>
          <div>
            <h1>DataPilot Workspace</h1>
            <p>CSV / Excel / Parquet Profiling · Read-Only NL2SQL · AST-Sandboxed Python · Stat Tests</p>
          </div>
        </div>
        <span className="badge warn">Demo Dataset: Synthetic SaaS Telemetry (300 rows)</span>
      </header>

      <nav className="tabs">
        <button className={`tab-btn ${tab === 'profile' ? 'active' : ''}`} onClick={() => setTab('profile')}><BarChart3 size={14} /> Profile &amp; Anomalies</button>
        <button className={`tab-btn ${tab === 'query' ? 'active' : ''}`} onClick={() => setTab('query')}><Database size={14} /> NL2SQL &amp; Sandboxed Python</button>
        <button className={`tab-btn ${tab === 'report' ? 'active' : ''}`} onClick={() => setTab('report')}><FileText size={14} /> Reproducible Report</button>
      </nav>

      {tab === 'profile' && profile && (
        <>
          <div className="kpi-grid">
            <div className="card"><div className="kpi-label">Rows / Columns</div><div className="kpi-val">{profile.row_count} / {profile.column_count}</div></div>
            <div className="card"><div className="kpi-label">Missing Cells</div><div className="kpi-val">{profile.columns.reduce((a, b) => a + b.missing_count, 0)}</div></div>
            <div className="card"><div className="kpi-label">IQR Outliers Flagged</div><div className="kpi-val">{profile.columns.reduce((a, b) => a + (b.iqr_outliers ?? 0), 0)}</div></div>
            <div className="card"><div className="kpi-label">Top Correlation</div><div className="kpi-val">{profile.top_correlations[0]?.pearson_r ?? 0}</div></div>
          </div>
          <div className="card">
            <table>
              <thead><tr><th>Column</th><th>Type</th><th>Missing</th><th>Unique</th><th>Mean</th><th>IQR Outliers</th></tr></thead>
              <tbody>
                {profile.columns.map((c) => (
                  <tr key={c.name}>
                    <td className="mono">{c.name}</td>
                    <td>{c.dtype}</td>
                    <td className="mono">{c.missing_count} ({c.missing_pct}%)</td>
                    <td className="mono">{c.unique_count}</td>
                    <td className="mono">{c.mean ?? '-'}</td>
                    <td className="mono">{c.iqr_outliers ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === 'query' && (
        <div className="grid-2">
          <div className="card">
            <div className="row" style={{ marginBottom: 10 }}>
              <input style={{ flex: 1 }} value={question} onChange={(e) => setQuestion(e.target.value)} />
              <button className="btn primary" onClick={() => void load()}>Run NL2SQL</button>
            </div>
            {sqlRes && (
              <>
                <span className="badge ok"><ShieldCheck size={12} style={{ marginRight: 4 }} />Read-Only SQLite ({sqlRes.duration_ms}ms)</span>
                <pre className="box mono">{sqlRes.sql}</pre>
                <table>
                  <thead><tr>{sqlRes.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                  <tbody>{sqlRes.rows.map((r, i) => <tr key={i}>{sqlRes.columns.map((c) => <td key={c} className="mono">{String(r[c])}</td>)}</tr>)}</tbody>
                </table>
              </>
            )}
          </div>
          <div className="card">
            <strong><Code2 size={14} style={{ verticalAlign: 'middle' }} /> AST-Sandboxed Python Anomaly Trace</strong>
            {pyRes && (
              <>
                <pre className="box mono">{pyRes.code}</pre>
                <table>
                  <thead><tr>{pyRes.columns.slice(0, 5).map((c) => <th key={c}>{c}</th>)}</tr></thead>
                  <tbody>{pyRes.rows.slice(0, 6).map((r, i) => <tr key={i}>{pyRes.columns.slice(0, 5).map((c) => <td key={c} className="mono">{String(r[c])}</td>)}</tr>)}</tbody>
                </table>
              </>
            )}
          </div>
        </div>
      )}

      {tab === 'report' && (
        <div className="card">
          <strong>Reproducible Analytical Report &amp; Execution Traces</strong>
          <pre className="box">{reportMd}</pre>
        </div>
      )}
    </div>
  );
}
