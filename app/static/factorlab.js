"use strict";
// Factor Lab (Phase 3): which of the engine's readings carry information about a trade's result after costs?
// python -m quantscreen.edge factors writes backtests/edge/factor_audit.json; /api/factorlab serves it. Every number comes
// from that file; this page lays it out. Opens inside the Edge Report view. Relies on $, esc, num, isNum, fmtR, pctx (edge.js).

const flState = { data: null, filter: "all" };

async function showFactorLab() {
  hideOtherViews();
  $("#edgeView").hidden = false;
  $("#edgeBody").innerHTML = `<p class="muted small">Loading the factor audit...</p>`;
  try {
    const r = await fetch("/api/factorlab");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Factor audit unavailable (${r.status})`);
    flState.data = d;
    renderFactorLab();
  } catch (e) { $("#edgeBody").innerHTML = `<p class="small age-bad">${esc(e.message)}</p>`; }
  $("#edgeView").scrollIntoView({ behavior: "smooth", block: "start" });
}

const ci = (c) => (c && (isNum(c[0]) || isNum(c[1])) ? `${c[0] ?? "–"} to ${c[1] ?? "–"}` : "–");
const VCLASS = { KEEP: "up", MERGE: "muted", DROP: "down" };

function renderFactorLab() {
  const a = flState.data;
  if (!a || !a.features) { $("#edgeBody").innerHTML = `<p class="small muted">No factor audit yet: run <code>python -m quantscreen.edge factors</code> on the Mac.</p>`; return; }
  const m = a.meta, f = m.filter, dv = a.development, h = a.holdout;
  const counts = a.counts;
  const rows = a.features.filter((r) => flState.filter === "all" || r.verdict === flState.filter)
    .sort((x, y) => ({ KEEP: 0, MERGE: 1, DROP: 2 }[x.verdict] - { KEEP: 0, MERGE: 1, DROP: 2 }[y.verdict]) || ((y.lift?.est ?? -9) - (x.lift?.est ?? -9)));
  const chip = (k, label) => `<button type="button" class="btn small-btn ${flState.filter === k ? "" : "ghost"}" data-flf="${k}">${esc(label)}</button>`;
  const hres = h.result;
  $("#edgeBody").innerHTML = `
    <div class="card"><div class="card-h"><h2>Factor Lab</h2><span class="small muted">run ${esc(a.run_id)} · generated ${esc(a.generated)} UTC</span>
      <button type="button" class="btn small-btn ghost" id="flBack">Edge Report</button></div>
      <ul class="bullets small">${a.summary.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <p class="small muted">Development ${dv.n} trades ${esc(dv.from)} to ${esc(dv.to)}; walk-forward out-of-sample ${dv.oos_n} trades ${esc(dv.oos_from)} to ${esc(dv.oos_to)}
        (${dv.folds.length} quarters, expanding window, training trades close a day before each test quarter).
        Holdout from ${esc(h.start)} (${h.n} trades): ${hres ? "read once, below" : "not read yet"}.</p></div>
    ${hres ? `<div class="card"><div class="card-h"><h2>Holdout</h2><span class="small muted">${esc(hres.from)} to ${esc(hres.to)} · read once for ${esc(h.release)}</span></div>
      <ul class="bullets small">${hres.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
    <div class="card"><div class="card-h"><h2>Meta-model</h2><span class="small muted">P(trade wins after costs), refitted each quarter, out-of-sample</span></div>
      <p class="small">Readings (${m.features.length}, one per cluster, chosen on the first training block only): ${m.features.map(esc).join(", ")}.</p>
      <p class="small">Brier ${m.brier_model} vs ${m.brier_base_rate} for the training win rate (skill ${num(100 * m.brier_skill, 2)}%, 95% interval on the gain ${ci(m.brier_gain.ci95)}) · AUC ${m.auc ?? "–"} (0.5 = no better than a coin).</p>
      <p class="small">Taking only trades it rates above the base rate: ${f.taken_n} of ${m.oos_n} at ${fmtR(f.taken_r)} vs ${fmtR(f.all_r)} for all (lift ${fmtR(f.lift.est)}, 95% interval ${ci(f.lift.ci95)}).
        Meets the objective: ${f.objective_taken?.meets ? "yes" : "no"}.</p>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Decile</th><th class="num">Trades</th><th class="num">Predicted win</th><th class="num">Actual win</th><th class="num">Avg R</th></tr></thead><tbody>
      ${m.calibration.map((c) => `<tr><td>${c.decile}</td><td class="num">${c.n}</td><td class="num">${pctx(c.predicted)}</td><td class="num">${pctx(c.actual)}</td><td class="num">${fmtR(c.avg_r)}</td></tr>`).join("")}</tbody></table></div>
      <div class="sub-h">Each reading's part (mean |SHAP|, log-odds) and what removing it does</div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Reading</th><th class="num">Mean |SHAP|</th><th class="num">Brier change without it</th><th class="num">Bonferroni interval</th></tr></thead><tbody>
      ${m.features.map((c) => `<tr><td>${esc(c)}</td><td class="num">${num(m.shap_mean_abs[c], 4)}</td><td class="num">${num(m.drop_one[c].est, 5)}</td><td class="num">${ci(m.drop_one[c].ci_bonf)}</td></tr>`).join("")}</tbody></table></div>
      <p class="small muted">A positive Brier change means the model is worse without the reading. Win rate is reported, never optimised.</p></div>
    <div class="card"><div class="card-h"><h2>Every reading</h2><span class="small muted">${a.settings.tests} tested · Bonferroni z ${a.settings.z_bonferroni}</span></div>
      <p>${chip("all", `All ${a.features.length}`)} ${chip("KEEP", `Keep ${counts.KEEP}`)} ${chip("MERGE", `Merge ${counts.MERGE}`)} ${chip("DROP", `Drop ${counts.DROP}`)}</p>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Reading</th><th class="num">Coverage</th><th class="num">IC</th><th class="num">Same sign</th>
        <th class="num">OOS lift</th><th class="num">Bonferroni interval</th><th class="num">VIF</th><th>Verdict</th><th>Why</th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td class="wrap" style="min-width:160px">${esc(r.feature)}${r.directional ? "" : ' <small class="muted">(no direction)</small>'}</td><td class="num">${pctx(r.coverage)}</td>
        <td class="num">${isNum(r.ic) ? num(r.ic, 3) : "–"}</td><td class="num">${isNum(r.ic_same_sign_share) ? pctx(r.ic_same_sign_share) : "–"}</td>
        <td class="num">${fmtR(r.lift?.est)}</td><td class="num">${ci(r.lift?.ci_bonf)}</td><td class="num">${r.vif ?? "–"}</td>
        <td><b class="${VCLASS[r.verdict]}">${esc(r.verdict)}</b></td><td class="small wrap">${esc(r.reason)}</td></tr>`).join("")}</tbody></table></div>
      <p class="small muted">IC: Spearman correlation with net R on development trades (in-sample). Same sign: share of quarters with the overall sign.
        OOS lift: in each test quarter, trades on the side of the training median that the training IC favours, minus all trades that quarter.
        Directional readings are signed by the trade's side (+ agrees with the trade).</p></div>
    <div class="card"><div class="card-h"><h2>Duplicates</h2><span class="small muted">clusters at |Spearman| ≥ ${a.settings.rho_merge}</span></div>
      <ul class="bullets small">${a.clusters.map((c) => `<li><b>${esc(c.representative)}</b> stands for ${c.members.filter((x) => x !== c.representative).map(esc).join(", ")}</li>`).join("")}</ul></div>
    <div class="card"><p class="small muted">${a.caveats.map(esc).join(" ")}</p></div>`;
  $("#flBack")?.addEventListener("click", showEdge);
  document.querySelectorAll("[data-flf]").forEach((b) => b.addEventListener("click", () => { flState.filter = b.dataset.flf; renderFactorLab(); }));
}

document.addEventListener("DOMContentLoaded", () => {
  $("#factorLabBtn")?.addEventListener("click", showFactorLab);
});
