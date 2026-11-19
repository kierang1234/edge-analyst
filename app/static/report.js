"use strict";
// "Download PDF": the open dashboard (Invest or Trade) as a shareable PDF: header, chart picture, every card's text and tables,
// and the latest AI analysis if there is one. Built in the browser with jsPDF, loaded only when the button is pressed.
// Relies on `state`, `$` and `toast` from app.js.

const REPORT_LIBS = [
  "https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js",
  "https://cdnjs.cloudflare.com/ajax/libs/jspdf-autotable/3.8.2/jspdf.plugin.autotable.min.js",
];
let reportLibs = null;

// Subresource Integrity: the browser refuses a file whose contents don't match these hashes
const SRI = {
  "https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js": "sha384-JcnsjUPPylna1s1fvi1u12X5qjY5OL56iySh75FdtrwhO/SWXgMjoVqcKyIIWOLk",
  "https://cdnjs.cloudflare.com/ajax/libs/jspdf-autotable/3.8.2/jspdf.plugin.autotable.min.js": "sha384-fCAW/rDWORTbQXSiB7mOg0QtQ5c+r0f544y6XoKjuVva0nMBlCpNUjiFeG5iMdS3",
};

function loadScript(src) {
  return new Promise((ok, fail) => {
    const s = document.createElement("script");
    s.src = src;
    if (SRI[src]) { s.integrity = SRI[src]; s.crossOrigin = "anonymous"; }
    s.onload = ok;
    s.onerror = () => fail(new Error("Couldn't load the PDF maker. Check your connection and try again."));
    document.head.appendChild(s);
  });
}

function reportReady() {
  // one after the other: the table plugin attaches itself to jsPDF
  reportLibs = reportLibs || REPORT_LIBS.reduce((p, src) => p.then(() => loadScript(src)), Promise.resolve()).catch((e) => { reportLibs = null; throw e; });
  return reportLibs;
}

// The PDF's built-in font covers Latin-1 only: swap the symbols the site uses for plain equivalents.
const pdfText = (s) => String(s ?? "")
  .replace(/[–—−]/g, "-").replace(/[‘’]/g, "'").replace(/[“”]/g, '"')
  .replace(/…/g, "...").replace(/≈/g, "~").replace(/→/g, "->").replace(/←/g, "<-").replace(/↑/g, "up").replace(/↓/g, "down")
  .replace(/✓|✔/g, "[yes]").replace(/✗|✘/g, "[no]").replace(/€/g, "EUR").replace(/≥/g, ">=").replace(/≤/g, "<=")
  .replace(/[^\x09\x0A\x0D\x20-\x7E\xA0-\xFF]/g, "")
  .replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();

// What a card says, without its controls, charts and tables (tables are drawn as tables).
function cardText(card) {
  const c = card.cloneNode(true);
  c.querySelectorAll("table, button, input, select, form, .chart, canvas, .tabs, .smc-toggles, .legend, .key-hint, [data-handoff], details, .sizer, script, style")
    .forEach((n) => n.remove());
  const h = c.querySelector("h2");
  const title = h ? h.textContent : "";
  if (h) h.remove();
  // innerText needs the clone in the page to keep line breaks
  c.style.position = "absolute"; c.style.left = "-99999px"; c.style.width = `${card.clientWidth}px`; c.hidden = false;
  document.body.appendChild(c);
  // a row laid out side by side on screen (date · event · source) becomes one line, innermost rows first
  [...c.querySelectorAll("*")].reverse().forEach((el) => {
    const cs = getComputedStyle(el);
    const row = cs.display.includes("flex") ? !cs.flexDirection.startsWith("column")
      : cs.display.includes("grid") && el.children.length <= 4 && [...el.children].every((k) => k.textContent.trim().length < 40 && !k.querySelector("div div"));
    if (el.children.length > 1 && row) {
      const t = el.innerText.trim();
      if (t.split("\n").length <= 6) el.textContent = t.replace(/\s*\n+\s*/g, "  ");
    }
  });
  c.querySelectorAll("li").forEach((li) => { li.textContent = `- ${li.innerText.trim().replace(/\s*\n+\s*/g, " ")}`; });
  const text = c.innerText;
  c.remove();
  return { title: pdfText(title), text: pdfText(text) };
}

function chartImage(trade) {
  const ch = trade ? state.tchart : state.chart;
  try {
    const canvas = ch?.takeScreenshot?.();
    // JPEG on white keeps the file small enough to send (a PNG of a retina chart is several MB)
    if (!canvas) return null;
    const out = document.createElement("canvas");
    const scale = Math.min(1, 1400 / canvas.width);
    out.width = Math.round(canvas.width * scale); out.height = Math.round(canvas.height * scale);
    const g = out.getContext("2d");
    g.fillStyle = "#ffffff"; g.fillRect(0, 0, out.width, out.height);
    g.drawImage(canvas, 0, 0, out.width, out.height);
    return { url: out.toDataURL("image/jpeg", 0.85), w: out.width, h: out.height };
  } catch { return null; }
}

async function downloadReport() {
  const trade = !$("#tdash").hidden;
  const dash = trade ? $("#tdash") : $("#dash");
  if (dash.hidden) { toast("Open a market first, then download its report."); return; }
  toast("Making the PDF...", 15000);
  try {
    await reportReady();
  } catch (e) { toast(e.message); return; }
  const { jsPDF } = window.jspdf;
  const doc = new jsPDF({ unit: "pt", format: "a4" });
  const W = doc.internal.pageSize.getWidth(), H = doc.internal.pageSize.getHeight(), M = 40, TW = W - 2 * M;
  let y = M;
  const room = (need) => { if (y + need > H - M) { doc.addPage(); y = M; } };
  const para = (s, size = 9.5, style = "normal", color = [30, 30, 30]) => {
    if (!s) return;
    doc.setFont("helvetica", style); doc.setFontSize(size); doc.setTextColor(...color);
    for (const line of doc.splitTextToSize(s, TW)) { room(size * 1.4); doc.text(line, M, y + size); y += size * 1.4; }
  };

  const p = trade ? state.tpack : state.pack;
  const sym = (p?.symbol || $("#tickerInput").value || "market").toUpperCase();
  const name = pdfText((trade ? $("#tName") : $("#qName")).innerText);
  const price = pdfText((trade ? $("#tPrice") : $("#qPrice")).innerText);
  const sub = pdfText((trade ? $("#tAge") : $("#qChg")).innerText);
  const when = new Date();
  para("Edge Analyst report", 9, "bold", [37, 99, 235]);
  para(name || sym, 18, "bold", [17, 17, 17]);
  para(`${trade ? "Trade (day-trading) view" : "Invest view"} · price ${price}${sub ? ` · ${sub}` : ""}`, 10, "normal", [75, 85, 99]);
  para(`Made ${when.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}. Levels move with the market: check them again before acting.`, 8.5, "italic", [107, 114, 128]);
  y += 6;

  const img = chartImage(trade);
  if (img) {
    const h = Math.min(TW * img.h / img.w, 300);
    room(h + 18);
    para(`Chart (${trade ? state.ttf : state.tf})`, 11, "bold");
    doc.addImage(img.url, "JPEG", M, y, h * img.w / img.h, h);
    y += h + 10;
  }

  // top-level cards and the ones inside the collapsed Details section (open or not), but not the section itself
  const cards = [...dash.querySelectorAll(":scope > .card, :scope > .grid2 > .card, :scope > details > .card, :scope > details > .grid2 > .card")]
    .filter((c) => !c.hidden && !c.classList.contains("quote") && !c.classList.contains("more-details"));
  for (const card of cards) {
    const { title, text } = cardText(card);
    const tables = [...card.querySelectorAll("table")].filter((t) => t.rows.length);
    if (!title && !text && !tables.length) continue;
    room(40);
    y += 6;
    doc.setDrawColor(229, 231, 235); doc.line(M, y - 4, W - M, y - 4);
    para(title, 12, "bold", [17, 17, 17]);
    para(text);
    for (const t of tables) {
      room(40);
      doc.autoTable({ html: t, startY: y + 2, margin: { left: M, right: M }, styles: { fontSize: 8, cellPadding: 3 },
        headStyles: { fillColor: [31, 41, 55] }, didParseCell: (d) => { d.cell.text = d.cell.text.map(pdfText); } });
      y = doc.lastAutoTable.finalY + 8;
    }
  }

  const ai = [...document.querySelectorAll("#thread .msg.ai .body")].pop();
  if (ai && ai.innerText.trim()) {
    room(40); y += 6;
    para("AI analysis (latest reply in the chat)", 12, "bold", [17, 17, 17]);
    para(pdfText(ai.innerText));
  }

  y += 8;
  para("Not financial advice. No setup on this site has passed validation; plans are mechanical levels that haven't been backtested unless a " +
       "card says otherwise with its sample size. CFDs are leveraged and most retail CFD accounts lose money.", 8, "italic", [107, 114, 128]);
  const pages = doc.getNumberOfPages();
  for (let i = 1; i <= pages; i++) {
    doc.setPage(i); doc.setFont("helvetica", "normal"); doc.setFontSize(7.5); doc.setTextColor(150);
    doc.text(`Edge Analyst · ${sym} · page ${i} of ${pages}`, M, H - 20);
  }
  const stamp = `${when.getFullYear()}-${String(when.getMonth() + 1).padStart(2, "0")}-${String(when.getDate()).padStart(2, "0")}`;
  doc.save(`EdgeAnalyst_${sym.replace(/[^A-Z0-9._-]/gi, "")}_${stamp}.pdf`);
  $("#toast").hidden = true;
}

document.addEventListener("click", (e) => {
  if (e.target.closest("[data-report]")) downloadReport();
});
