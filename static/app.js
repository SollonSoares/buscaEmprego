const state = {
  presets: [],
  terms: [
    "Merendeiro(a)",
    "Auxiliar de Alimentação Escolar",
    "Manipulador de Alimentos",
    "Cozinheiro(a) Escolar",
  ],
  results: [],
  saved: [],
  quickLinks: [],
};

const el = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderChips() {
  const wrap = el("term-chips");
  wrap.innerHTML = state.terms
    .map(
      (t, idx) => `
      <span class="chip">
        ${escapeHtml(t)}
        <button type="button" data-idx="${idx}" title="Remover termo">&times;</button>
      </span>`
    )
    .join("");
  wrap.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.terms.splice(Number(btn.dataset.idx), 1);
      renderChips();
    });
  });
}

function addTerm(raw) {
  const val = raw.trim();
  if (!val) return;
  if (!state.terms.some((t) => t.toLowerCase() === val.toLowerCase())) {
    state.terms.push(val);
    renderChips();
  }
}

async function init() {
  renderChips();

  // Tabs
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      el(`tab-${tab.dataset.tab}`).classList.add("active");
    });
  });

  // Term input
  el("term-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      addTerm(el("term-input").value.replace(/,$/, ""));
      el("term-input").value = "";
    }
  });

  el("btn-search").addEventListener("click", runSearch);
  el("local-filter").addEventListener("input", renderResults);
  el("category-filter").addEventListener("change", renderResults);

  // Load presets & UFs
  const res = await fetch("/api/presets");
  const data = await res.json();
  state.presets = data.presets || [];

  const presetSel = el("preset-select");
  state.presets.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = p.name;
    presetSel.appendChild(opt);
  });
  presetSel.addEventListener("change", () => {
    const found = state.presets.find((p) => p.id === presetSel.value);
    if (found) {
      state.terms = [...found.terms];
      renderChips();
    }
  });

  const ufSel = el("uf-select");
  (data.ufs || []).forEach((uf) => {
    const opt = document.createElement("option");
    opt.value = uf;
    opt.textContent = uf;
    ufSel.appendChild(opt);
  });

  await loadSaved();
  await runSearch();
}

function getSelectedCategories() {
  return Array.from(document.querySelectorAll('input[name="category"]:checked')).map((c) => c.value);
}

async function runSearch() {
  if (el("term-input").value.trim()) {
    addTerm(el("term-input").value);
    el("term-input").value = "";
  }
  const btn = el("btn-search");
  const status = el("search-status");
  btn.disabled = true;
  status.textContent = "Consultando editais, PNCP, InfoJobs, Catho, Telegram e Web...";

  const payload = {
    terms: state.terms,
    city: el("city-input").value.trim(),
    uf: el("uf-select").value.trim(),
    categories: getSelectedCategories(),
    telegram_channels: el("tg-channels")
      .value.split(",")
      .map((s) => s.trim())
      .filter(Boolean),
    include_gender_variants: el("expand-variants").checked,
    max_per_source: 25,
  };

  try {
    const res = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    state.results = data.results || [];
    state.quickLinks = data.quick_links || [];

    renderDiagnostics(data);
    renderResults();
    renderQuickLinks();
    status.textContent = `Busca concluída: ${data.total} resultado(s) consolidado(s).`;
  } catch (err) {
    status.textContent = `Erro na busca: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

function renderDiagnostics(data) {
  el("diagnostics-bar").classList.remove("hidden");
  el("results-toolbar").classList.remove("hidden");

  el("variants-preview").innerHTML =
    `<strong>Termos buscados (${data.expanded_variants.length}):</strong> ` +
    data.expanded_variants.map((v) => escapeHtml(v)).join(" · ");

  el("source-statuses").innerHTML = (data.sources || [])
    .map(
      (s) => `
      <span class="status-pill ${s.ok ? "ok" : "err"}" title="${escapeHtml(s.error || "OK")}">
        ${escapeHtml(s.source)}: ${s.ok ? `${s.count} (${s.elapsed_ms}ms)` : "falha"}
      </span>`
    )
    .join("");
}

function renderResults() {
  const list = el("results-list");
  const textFilter = el("local-filter").value.trim().toLowerCase();
  const catFilter = el("category-filter").value;

  const savedIds = new Set(state.saved.map((s) => s.id));

  const filtered = state.results.filter((r) => {
    if (catFilter !== "all" && r.category !== catFilter) return false;
    if (textFilter) {
      const hay = `${r.title} ${r.company_or_org} ${r.location} ${r.snippet} ${r.source}`.toLowerCase();
      if (!hay.includes(textFilter)) return false;
    }
    return true;
  });

  el("results-count").textContent = filtered.length;

  if (!filtered.length) {
    list.innerHTML = `<div class="empty-state">Nenhum resultado encontrado com esses filtros. Tente remover o filtro de cidade ou usar a aba <strong>PDF, WhatsApp &amp; Portais</strong>.</div>`;
    return;
  }

  list.innerHTML = filtered
    .map((r) => {
      const isSaved = savedIds.has(r.id);
      return `
      <article class="job-card">
        <div class="job-top">
          <h3 class="job-title"><a href="${escapeHtml(r.url)}" target="_blank" rel="noopener">${escapeHtml(r.title)}</a></h3>
          <div class="badges">
            <span class="badge badge-${escapeHtml(r.category)}">${escapeHtml(r.contract_type || r.source)}</span>
          </div>
        </div>
        <div class="job-meta">
          ${r.company_or_org ? `<span>🏢 ${escapeHtml(r.company_or_org)}</span>` : ""}
          ${r.location ? `<span>📍 ${escapeHtml(r.location)}</span>` : ""}
          ${r.salary ? `<span>💰 ${escapeHtml(r.salary)}</span>` : ""}
          ${r.published_at ? `<span>📅 ${escapeHtml(r.published_at)}</span>` : ""}
          <span>🔎 ${escapeHtml(r.source)}</span>
        </div>
        ${r.snippet ? `<p class="job-snippet">${escapeHtml(r.snippet)}</p>` : ""}
        <div class="job-footer">
          <div class="matched-list">
            ${(r.matched_terms || []).map((m) => `<span class="match-tag">${escapeHtml(m)}</span>`).join("")}
          </div>
          <div class="job-actions">
            <button class="btn btn-secondary btn-sm btn-save" data-id="${escapeHtml(r.id)}" ${isSaved ? "disabled" : ""}>
              ${isSaved ? "✓ Salva" : "Salvar Vaga"}
            </button>
            <a class="btn btn-primary btn-sm" href="${escapeHtml(r.url)}" target="_blank" rel="noopener">Abrir Link</a>
          </div>
        </div>
      </article>`;
    })
    .join("");

  list.querySelectorAll(".btn-save").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const job = state.results.find((x) => x.id === btn.dataset.id);
      if (!job) return;
      await fetch("/api/saved", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...job, status: "Salva", notes: "" }),
      });
      await loadSaved();
      renderResults();
    });
  });
}

function renderQuickLinks() {
  const grid = el("quick-links-grid");
  grid.innerHTML = state.quickLinks
    .map(
      (q) => `
      <div class="quick-card">
        <div>
          <span class="quick-channel">${escapeHtml(q.channel)}</span>
          <h3>${escapeHtml(q.label)}</h3>
          <p class="muted">${escapeHtml(q.description)}</p>
        </div>
        <a class="btn btn-secondary btn-sm" href="${escapeHtml(q.url)}" target="_blank" rel="noopener">Abrir Busca</a>
      </div>`
    )
    .join("");
}

async function loadSaved() {
  const res = await fetch("/api/saved");
  state.saved = await res.json();
  el("saved-count").textContent = state.saved.length;
  renderSaved();
}

function renderSaved() {
  const list = el("saved-list");
  if (!state.saved.length) {
    list.innerHTML = `<div class="empty-state">Nenhuma vaga salva ainda. Clique em <strong>Salvar Vaga</strong> nos resultados para acompanhar aqui.</div>`;
    return;
  }

  const statuses = ["Salva", "Candidatado(a)", "Entrevista", "Arquivada"];
  list.innerHTML = state.saved
    .map(
      (s) => `
      <article class="job-card" data-saved-id="${escapeHtml(s.id)}">
        <div class="job-top">
          <h3 class="job-title"><a href="${escapeHtml(s.url)}" target="_blank" rel="noopener">${escapeHtml(s.title)}</a></h3>
          <span class="badge badge-${escapeHtml(s.category)}">${escapeHtml(s.contract_type || s.source)}</span>
        </div>
        <div class="job-meta">
          ${s.company_or_org ? `<span>🏢 ${escapeHtml(s.company_or_org)}</span>` : ""}
          ${s.location ? `<span>📍 ${escapeHtml(s.location)}</span>` : ""}
          ${s.salary ? `<span>💰 ${escapeHtml(s.salary)}</span>` : ""}
          <span>🔎 ${escapeHtml(s.source)}</span>
        </div>
        <div class="saved-controls">
          <select class="saved-status">
            ${statuses.map((st) => `<option value="${st}" ${s.status === st ? "selected" : ""}>${st}</option>`).join("")}
          </select>
          <input class="saved-notes" type="text" value="${escapeHtml(s.notes || "")}" placeholder="Anotações (prazo, documentos, contato...)" />
          <button class="btn btn-secondary btn-sm btn-update-saved" type="button">Atualizar</button>
          <button class="btn btn-secondary btn-sm btn-del-saved" type="button">Remover</button>
        </div>
      </article>`
    )
    .join("");

  list.querySelectorAll(".btn-update-saved").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const card = btn.closest(".job-card");
      const id = card.dataset.savedId;
      const item = state.saved.find((x) => x.id === id);
      if (!item) return;
      item.status = card.querySelector(".saved-status").value;
      item.notes = card.querySelector(".saved-notes").value;
      await fetch("/api/saved", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(item),
      });
      btn.textContent = "Salvo ✓";
      setTimeout(() => (btn.textContent = "Atualizar"), 1200);
    });
  });

  list.querySelectorAll(".btn-del-saved").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const card = btn.closest(".job-card");
      await fetch(`/api/saved/${encodeURIComponent(card.dataset.savedId)}`, { method: "DELETE" });
      await loadSaved();
      renderResults();
    });
  });
}

init();
