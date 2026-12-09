import React, { useCallback, useEffect, useState } from "react";
import { createClient } from "genlayer-js";
import { studionet } from "genlayer-js/chains";

const CONTRACT = "0x18cdDd6E190f0F863601653A1E94F3277441ED35";
const RPC = "https://studio.genlayer.com/api";
const EXPLORER = "https://explorer-studio.genlayer.com";
const readClient = () => createClient({ chain: studionet, endpoint: RPC });
const parse = (r) => { try { return typeof r === "string" ? JSON.parse(r) : r; } catch { return r; } };
const short = (a) => (a && a.length > 12 ? a.slice(0, 6) + "…" + a.slice(-4) : a || "");
async function sha256Hex(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
const verdictClass = (v) => {
  const s = String(v || "").toUpperCase();
  if (s.includes("GROUNDED") && !s.includes("NOT")) return "pill pill-grounded";
  if (s.includes("PARTIAL")) return "pill pill-partial";
  if (s.includes("REJECT")) return "pill pill-rejected";
  if (s.includes("REVOK") || s.includes("CHALLENG")) return "pill pill-challenged";
  return "pill pill-neutral";
};
const TABS = [
  ["overview", "Overview"],
  ["manuscripts", "Manuscripts"],
  ["register", "Register"],
  ["review", "Review"],
  ["assess", "Assess / Challenge"],
];

export default function App() {
  const [tab, setTab] = useState("overview");
  const [overview, setOverview] = useState(null);
  const [manuscripts, setManuscripts] = useState([]);
  const [reviews, setReviews] = useState({});
  const [account, setAccount] = useState("");
  const [credits, setCredits] = useState(null);
  const [theme, setTheme] = useState("dark");
  const [status, setStatus] = useState("Reading the ledger from chain…");
  const [form, setForm] = useState({ title: "", url: "", version: "v1", hash: "", rubric: "", tags: "",
    mid: "", coiText: "", reviewUrl: "", reviewHash: "", rid: "", counterUrl: "", counterHash: "", grounds: "" });
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const load = useCallback(async () => {
    try {
      const c = readClient();
      const ov = parse(await c.readContract({ address: CONTRACT, functionName: "get_overview", args: [] }));
      setOverview(ov);
      const ms = parse(await c.readContract({ address: CONTRACT, functionName: "list_manuscripts", args: [0n, 50n] })) || [];
      setManuscripts(ms);
      const all = {};
      for (const m of ms) {
        all[m.id] = parse(await c.readContract({ address: CONTRACT, functionName: "list_reviews", args: [BigInt(m.id)] })) || [];
      }
      setReviews(all);
      setStatus("Live from GenLayer Studio (chain 61999).");
    } catch (e) { setStatus("Chain read failed: " + String(e.message || e).slice(0, 160)); }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function connect() {
    if (!window.ethereum) { setStatus("No wallet found in this browser."); return; }
    const accounts = await window.ethereum.request({ method: "eth_requestAccounts" });
    try { await window.ethereum.request({ method: "wallet_switchEthereumChain", params: [{ chainId: "0xf22f" }] }); }
    catch { await window.ethereum.request({ method: "wallet_addEthereumChain", params: [{ chainId: "0xf22f", chainName: "GenLayer Studio", rpcUrls: [RPC], nativeCurrency: { name: "GEN", symbol: "GEN", decimals: 18 }, blockExplorerUrls: [EXPLORER] }] }); }
    setAccount(accounts[0]);
    const c = readClient();
    setCredits(String(parse(await c.readContract({ address: CONTRACT, functionName: "get_credits", args: [accounts[0].toLowerCase()] }))));
  }

  async function write(fn, args) {
    if (!account) { setStatus("Connect a wallet first."); return; }
    try {
      setStatus("Sending " + fn + "…");
      const c = createClient({ chain: studionet, account, provider: window.ethereum });
      let fees; try { fees = await c.estimateTransactionFees(); } catch { fees = undefined; }
      const hash = await c.writeContract({ address: CONTRACT, functionName: fn, args, fees });
      setStatus(fn + " sent: " + hash + " — waiting for finalization…");
      const receipt = await c.waitForTransactionReceipt({ hash, waitUntil: "finalized", retries: 360, interval: 5000 });
      setStatus(fn + " " + (receipt.txExecutionResultName || receipt.statusName || "done") + " · " + hash);
      await load();
    } catch (e) { setStatus(fn + " failed: " + String(e.message || e).slice(0, 200)); }
  }

  const stats = overview ? [
    ["Manuscripts", overview.n_manuscripts], ["Reviews", overview.n_reviews],
    ["Grounded", overview.n_grounded], ["Partial", overview.n_partial],
    ["Rejected", overview.n_rejected], ["Challenged", overview.n_challenged],
    ["Revoked", overview.n_revoked], ["Credits minted", overview.n_credits],
  ] : [];

  return (
    <div className="desk" data-theme={theme}>
      <div className="aurora" aria-hidden="true"><span className="orb orb-a" /><span className="orb orb-b" /><span className="orb orb-c" /></div>
      <div className="shell">
        <div className="sticky-top">
          <header className="topbar glass">
            <div className="brand">
              <h1>Peer<span className="grad">Proof</span></h1>
              <p className="brand-sub"><span className="live-dot" /> GenLayer Studio · 61999 · review grounding ledger</p>
            </div>
            <div className="wallet">
              <button type="button" className="theme-btn" aria-label="Toggle light and dark theme"
                onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
                {theme === "dark" ? "☀ Light" : "☾ Dark"}
              </button>
              {account ? <span className="account mono">{short(account)} · credits: {credits ?? "…"}</span>
                       : <button className="btn-primary btn-connect" onClick={connect}>Connect wallet</button>}
            </div>
          </header>
          <nav className="tabbar glass" role="tablist" aria-label="PeerProof sections">
            {TABS.map(([id, label]) => (
              <button key={id} type="button" role="tab" aria-selected={tab === id}
                className={"tab" + (tab === id ? " tab-active" : "")} onClick={() => setTab(id)}>
                {label}{id === "manuscripts" && manuscripts.length ? <span className="tab-count">{manuscripts.length}</span> : null}
              </button>
            ))}
          </nav>
        </div>

        <p className="status glass" role="status"><span className="live-dot" />{status}</p>

        <main className="panel-wrap">
          {tab === "overview" && (
            <section className="panel" role="tabpanel" aria-label="Overview">
              <div className="stats" aria-label="Ledger overview">{stats.map(([k, v]) => (
                <div key={k} className={"stat glass stat-" + k.toLowerCase().replace(/\s+/g, "-")}><b>{v}</b><span>{k}</span></div>))}
                {!overview && <p className="muted">Loading ledger stats from chain…</p>}
              </div>
              <div className="overview-grid">
                <div className="card glass">
                  <h2>How it works</h2>
                  <p className="muted compact">Validators check whether a review's claims actually appear in the manuscript — no quality scores, no hidden conflicts.</p>
                  <div className="verdict-legend" aria-label="Verdict types">
                    <span className="pill pill-grounded">GROUNDED</span>
                    <span className="pill pill-partial">PARTIAL</span>
                    <span className="pill pill-rejected">REJECTED</span>
                  </div>
                  <p className="muted compact">Credits mint only for GROUNDED reviews that pass the challenge window unflagged.</p>
                </div>
                <div className="card glass">
                  <h2>Start</h2>
                  <div className="start-grid">
                    <button onClick={() => setTab("manuscripts")}>Browse manuscripts</button>
                    <button onClick={() => setTab("register")}>Register manuscript</button>
                    <button onClick={() => setTab("review")}>Review a manuscript</button>
                    <button onClick={() => setTab("assess")}>Assess / challenge</button>
                  </div>
                </div>
              </div>
              <footer className="glass">
                <span>Contract <a className="mono" href={EXPLORER + "/address/" + CONTRACT} target="_blank" rel="noreferrer">{CONTRACT}</a></span>
                <button className="ghost" onClick={load}>Refresh from chain</button>
              </footer>
            </section>
          )}

          {tab === "manuscripts" && (
            <section className="panel paper glass" role="tabpanel" aria-label="Manuscripts">
              <div className="section-head"><h2>Manuscript desk</h2><span className="count-chip">{manuscripts.length} registered</span></div>
              <div className="ms-list">
                {manuscripts.length === 0 && <p className="muted empty">No manuscripts registered yet on this contract. <button className="link-btn" onClick={() => setTab("register")}>Register the first one</button></p>}
                {manuscripts.map((m) => (
                  <article key={m.id} className="ms">
                    <h3><span className="ms-id">#{m.id}</span> {m.title} <span className="chip">{m.version}</span>
                      <button className="mini-btn" onClick={() => { setForm({ ...form, mid: String(m.id) }); setTab("review"); }}>Review this</button></h3>
                    <p className="muted compact">{m.field_tags} · author <span className="mono">{short(m.author)}</span></p>
                    <p className="compact"><a href={m.manuscript_url} target="_blank" rel="noreferrer">Manuscript ↗</a>
                       <span className="mono hash"> sha256 {short(m.manuscript_hash)}</span></p>
                    <details><summary>Committed rubric (immutable)</summary>
                      <p>{m.rubric}</p><p className="mono hash">rubric sha256 {short(m.rubric_hash)}</p></details>
                    <div className="table-wrap">
                    <table><thead><tr><th>Review</th><th>Reviewer</th><th>Verdict</th><th>Status</th><th>Credit</th><th></th></tr></thead>
                    <tbody>{(reviews[m.id] || []).map((r) => (
                      <tr key={r.id}><td>#{r.id} <a href={r.review_url} target="_blank" rel="noreferrer">text ↗</a></td>
                      <td className="mono">{short(r.reviewer)}</td>
                      <td>{r.verdict ? <span className={verdictClass(r.verdict)}>{r.verdict}</span> : "—"}</td>
                      <td><span className={verdictClass(r.status)}>{r.status}</span>{r.challenge_verdict ? <> <span className={verdictClass(r.challenge_verdict)}>{r.challenge_verdict}</span></> : ""}{r.injection_flag === "DETECTED" ? <span className="pill pill-rejected">injection detected</span> : ""}</td><td>{r.credit}</td>
                      <td><button className="mini-btn" onClick={() => { setForm({ ...form, rid: String(r.id) }); setTab("assess"); }}>Assess</button></td></tr>))}
                      {(reviews[m.id] || []).length === 0 && <tr><td colSpan="6" className="muted">No reviews yet — COI commit first, then review.</td></tr>}
                    </tbody></table>
                    </div>
                  </article>))}
              </div>
            </section>
          )}

          {tab === "register" && (
            <section className="panel card glass form-panel" role="tabpanel" aria-label="Register manuscript">
              <p className="step">Step 01</p><h2>Register manuscript</h2>
              <div className="form-grid">
                <input placeholder="Title" value={form.title} onChange={set("title")} />
                <input placeholder="Manuscript URL (https)" value={form.url} onChange={set("url")} />
                <input placeholder="Version (e.g. v1)" value={form.version} onChange={set("version")} />
                <input placeholder="SHA-256 of extracted manuscript text" value={form.hash} onChange={set("hash")} />
                <input placeholder="Field tags" value={form.tags} onChange={set("tags")} />
                <textarea className="span-2" placeholder="Grounding rubric (hash-bound, immutable)" value={form.rubric} onChange={set("rubric")} />
              </div>
              <button className="btn-primary btn-block" onClick={() => write("register_manuscript", [form.title, form.url, form.version, form.hash.trim().toLowerCase(), form.rubric, form.tags])}>Register</button>
            </section>
          )}

          {tab === "review" && (
            <section className="panel card glass form-panel" role="tabpanel" aria-label="Review a manuscript">
              <p className="step">Step 02</p><h2>Review a manuscript</h2>
              <div className="form-grid">
                <div className="form-col">
                  <input placeholder="Manuscript ID" inputMode="numeric" value={form.mid} onChange={set("mid")} />
                  <textarea placeholder="Conflict-of-interest disclosure (hash committed first, text revealed with the review)" value={form.coiText} onChange={set("coiText")} />
                  <button className="btn-block" onClick={async () => write("commit_coi", [BigInt(form.mid || 0), await sha256Hex(form.coiText)])}>1 · Commit COI hash</button>
                </div>
                <div className="form-col">
                  <input placeholder="Review URL (https)" value={form.reviewUrl} onChange={set("reviewUrl")} />
                  <input placeholder="SHA-256 of extracted review text" value={form.reviewHash} onChange={set("reviewHash")} />
                  <button className="btn-primary btn-block" onClick={() => write("submit_review", [BigInt(form.mid || 0), form.reviewUrl, form.reviewHash.trim().toLowerCase(), form.coiText])}>2 · Submit review + reveal COI</button>
                </div>
              </div>
            </section>
          )}

          {tab === "assess" && (
            <section className="panel card glass form-panel" role="tabpanel" aria-label="Assess, challenge and credit">
              <p className="step">Step 03</p><h2>Assess · challenge · credit</h2>
              <div className="form-grid">
                <input placeholder="Review ID" inputMode="numeric" value={form.rid} onChange={set("rid")} />
                <div className="row assess-row">
                  <button onClick={() => write("assess_review", [BigInt(form.rid || 0)])}>Assess grounding</button>
                  <button onClick={() => write("finalize_credit", [BigInt(form.rid || 0)])}>Finalize credit</button>
                  <button onClick={() => write("resolve_challenge", [BigInt(form.rid || 0)])}>Resolve challenge</button>
                </div>
                <input placeholder="Counter-evidence URL (https)" value={form.counterUrl} onChange={set("counterUrl")} />
                <input placeholder="SHA-256 of extracted counter-evidence text" value={form.counterHash} onChange={set("counterHash")} />
                <textarea className="span-2" placeholder="Challenge grounds" value={form.grounds} onChange={set("grounds")} />
              </div>
              <button className="btn-primary btn-block" onClick={() => write("challenge_review", [BigInt(form.rid || 0), form.counterUrl, form.counterHash.trim().toLowerCase(), form.grounds])}>File public challenge</button>
              <p className="muted compact">Credits mint only for GROUNDED reviews that pass the challenge window unflagged. Revocation happens only through a challenge resolved by validator consensus.</p>
            </section>
          )}
        </main>
      </div>
    </div>
  );
}
