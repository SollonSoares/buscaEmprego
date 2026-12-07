const state = {
  staticMode: false,
  staticData: null,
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

const STORAGE_KEY = "busca_emprego_saved_v1";
const el = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function norm(str) {
  return String(str || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function expandVariantsLocal(terms, includeVariants) {
  const out = [];
  const seen = new Set();
  const add = (v) => {
    const clean = v.trim();
    const k = norm(clean);
    if (clean && !seen.has(k)) {
      seen.add(k);
      out.push(clean);
    }
  };
  for (const t of terms) {
    add(t);
    if (!includeVariants) continue;
    if (t.toLowerCase().includes("(a)")) {
      add(t.replace(/\(a\)/gi, ""));
      add(t.replace(/o\(a\)/gi, "a").replace(/\(a\)/gi, "a"));
    }
    if (norm(t).endsWith(" escolar")) {
      const root = t.slice(0, -" escolar".length).trim();
      add(root.replace(/\(a\)/gi, ""));
      add(root.replace(/o\(a\)/gi, "a").replace(/\(a\)/gi, "a"));
    }
  }
  return out;
}

function buildQuickLinksLocal(terms, city, uf) {
  const loc = [city, uf].filter(Boolean).join(" ").trim();
  const shortTerms = terms.slice(0, 4).map((t) => t.replace(/\(a\)/gi, "").trim()).filter(Boolean);
  const orBlock = shortTerms.length ? shortTerms.map((t) => `"${t}"`).join(" OR ") : '"Merendeiro"';
  const first = shortTerms[0] || "Merendeira";
  const gUrl = (q) => `https://www.google.com/search?q=${encodeURIComponent(q)}`;

  return [
    {
      label: "Editais em PDF (Google)",
      channel: "PDF / Editais",
      description: "Busca direta por editais oficiais e anexos de cargos em PDF.",
      url: gUrl(`(${orBlock}) edital 2026 filetype:pdf ${loc}`.trim()),
    },
    {
      label: "Telegram (Canais Públicos)",
      channel: "Telegram",
      description: "Busca postagens em canais públicos do Telegram (t.me/s/).",
      url: gUrl(`site:t.me/s (${orBlock}) ${loc}`.trim()),
    },
    {
      label: "Grupos WhatsApp de Vagas",
      channel: "WhatsApp",
      description: "Localiza convites e divulgações públicas de grupos de vagas no WhatsApp.",
      url: gUrl(`(site:chat.whatsapp.com OR "grupo whatsapp" vagas) (${orBlock}) ${loc}`.trim()),
    },
    {
      label: "Gupy (Empresas Terceirizadas)",
      channel: "Gupy",
      description: "Vagas corporativas e terceirizadas hospedadas na plataforma Gupy.",
      url: gUrl(`site:gupy.io (${orBlock}) ${loc}`.trim()),
    },
    {
      label: "Indeed Brasil",
      channel: "Indeed",
      description: "Busca direta no Indeed com os termos selecionados e localização.",
      url: `https://br.indeed.com/jobs?q=${encodeURIComponent(first)}&l=${encodeURIComponent(loc)}`,
    },
    {
      label: "Trabalha Brasil",
      channel: "Trabalha Brasil",
      description: "Busca no portal Trabalha Brasil por vagas operacionais e escolares.",
      url: `https://www.trabalhabrasil.com.br/vagas-empregos/${encodeURIComponent(first.toLowerCase().replace(/\s+/g, "-"))}`,
    },
    {
      label: "Querido Diário (Diários Oficiais)",
      channel: "Diários Oficiais",
      description: "Busca nomeações, contratos e processos seletivos em Diários Oficiais municipais.",
      url: `https://queridodiario.ok.org.br/pesquisa?querystring=${encodeURIComponent(`"${first}" ${loc}`.trim())}`,
    },
    {
      label: "PNCP (Contratos & Terceirização)",
      channel: "PNCP",
      description: "Licitações de alimentação escolar e fornecimento de mão de obra no PNCP.",
      url: `https://pncp.gov.br/app/editais?q=${encodeURIComponent(`alimentacao escolar ${loc}`.trim())}`,
    },
  ];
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

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      el(`tab-${tab.dataset.tab}`).classList.add("active");
    });
  });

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

  el("btn-export-csv").addEventListener("click", (e) => {
    if (!state.staticMode) return;
    e.preventDefault();
    exportSavedCsvLocal();
  });

  let data = null;
  try {
    const res = await fetch("/api/presets");
    if (!res.ok) throw new Error("API unavailable");
    data = await res.json();
  } catch {
    state.staticMode = true;
    const sRes = await fetch("./data/latest.json");
    state.staticData = await sRes.json();
    data = { presets: state.staticData.presets || [], ufs: state.staticData.ufs || [] };
  }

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
  const city = el("city-input").value.trim();
  const uf = el("uf-select").value.trim();
  const categories = getSelectedCategories();
  const includeVariants = el("expand-variants").checked;

  if (state.staticMode) {
    const variants = expandVariantsLocal(state.terms, includeVariants);
    const normVariants = variants.map(norm).filter(Boolean);
    const allItems = (state.staticData && state.staticData.results) || [];
    const filtered = allItems.filter((item) => {
      if (!categories.includes(item.category)) return false;
      const hay = norm(`${item.title} ${item.company_or_org} ${item.location} ${item.uf} ${item.snippet} ${(item.matched_terms || []).join(" ")}`);
      if (uf && norm(item.uf) !== norm(uf) && !hay.includes(norm(uf))) {
        if (!(uf.toUpperCase() === "DF" && hay.includes("brasilia"))) return false;
      }
      if (city && !hay.includes(norm(city))) return false;
      if (normVariants.length && !normVariants.some((v) => hay.includes(v))) return false;
      return true;
    });

    const data = {
      expanded_variants: variants,
      sources: state.staticData.sources || [],
      results: filtered,
      quick_links: buildQuickLinksLocal(state.terms, city, uf),
      total: filtered.length,
    };
    state.results = data.results;
    state.quickLinks = data.quick_links;
    renderDiagnostics(data);
    renderResults();
    renderQuickLinks();
    status.textContent = `Modo GitHub Pages (snapshot de ${state.staticData.generated_at}): ${data.total} resultado(s).`;
    return;
  }

  btn.disabled = true;
  status.textContent = "Consultando editais, PNCP, InfoJobs, Catho, Telegram e Web...";

  const payload = {
    terms: state.terms,
    city,
    uf,
    categories,
    telegram_channels: el("tg-channels")
      .value.split(",")
      .map((s) => s.trim())
      .filter(Boolean),
    include_gender_variants: includeVariants,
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
      const item = { ...job, status: "Salva", notes: "" };
      if (state.staticMode) {
        const cur = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
        if (!cur.some((x) => x.id === item.id)) cur.unshift(item);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(cur));
      } else {
        await fetch("/api/saved", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(item),
        });
      }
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

function exportSavedCsvLocal() {
  const rows = [["Status", "Cargo/Título", "Órgão/Empresa", "Local", "UF", "Salário", "Fonte", "Tipo", "Data", "Notas", "Link"]];
  for (const j of state.saved) {
    rows.push([j.status, j.title, j.company_or_org, j.location, j.uf, j.salary, j.source, j.contract_type, j.published_at, j.notes, j.url]);
  }
  const csv = "\uFEFF" + rows.map((r) => r.map((v) => `"${String(v || "").replace(/"/g, '""')}"`).join(";")).join("\r\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "vagas_salvas.csv";
  a.click();
}

async function loadSaved() {
  if (state.staticMode) {
    state.saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
  } else {
    const res = await fetch("/api/saved");
    state.saved = await res.json();
  }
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
      if (state.staticMode) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(state.saved));
      } else {
        await fetch("/api/saved", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(item),
        });
      }
      btn.textContent = "Salvo ✓";
      setTimeout(() => (btn.textContent = "Atualizar"), 1200);
    });
  });

  list.querySelectorAll(".btn-del-saved").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const card = btn.closest(".job-card");
      const id = card.dataset.savedId;
      if (state.staticMode) {
        state.saved = state.saved.filter((x) => x.id !== id);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(state.saved));
      } else {
        await fetch(`/api/saved/${encodeURIComponent(id)}`, { method: "DELETE" });
      }
      await loadSaved();
      renderResults();
    });
  });
}

init();
