const state = {
  sources: [],
  sourceTotals: { total: 0, new: 0 },
  selectedSources: new Set(),
  selectedInitialized: false,
  filterSource: "all",
  jobs: [],
  runs: [],
  pollingTimer: null,
  threadMode: false,
  isExtracting: false,
  batchSources: [],
  scanBySource: {},
  activeScanSources: [],
  lastScanSnapshot: null,
};

const LEVEL_LABELS = {
  estagio: "🎓 Estágio",
  trainee: "🌱 Trainee",
  junior: "🚀 Júnior",
};

const MODE_LABELS = {
  remoto: "Remoto",
  hibrido: "Híbrido",
  presencial: "Presencial",
  nao_informado: "Não informado",
};

const STATUS_LABELS = {
  new: "Nova",
  approved: "Aprovada",
  posted: "Postada",
  ignored: "Ignorada",
};

const URL_RE = /https?:\/\/\S+/g;

function twitterCharLength(text) {
  let len = 0;
  let last = 0;
  URL_RE.lastIndex = 0;
  let match;
  while ((match = URL_RE.exec(text)) !== null) {
    len += match.index - last;
    len += 23;
    last = match.index + match[0].length;
  }
  len += text.length - last;
  return len;
}

function formatTwoDigits(value) {
  const num = Math.max(0, Number(value) || 0);
  return String(num).padStart(2, "0");
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.add("hidden"), 3200);
}

function formatDateTimeBR(isoStr) {
  if (!isoStr) return "—";
  const d = new Date(isoStr);
  return d.toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function fetchJSON(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Erro na requisição");
  }
  return res.json();
}

function initFallingPetals() {
  const layer = document.getElementById("petalsLayer");
  if (!layer) return;

  const petalTemplates = [
    (main, shadow) => `
      <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M18 4C11 6 7 13 9 20C10.8 25.5 17 28 21.5 26C25 24.4 25.8 18.8 23.2 13.5C21.5 10 20.5 6.5 18 4Z" fill="${shadow}" opacity="0.65" transform="translate(2 1.5)"/>
        <path d="M17 3C10.2 5.4 6.4 12.2 8.4 19.2C10.2 24.8 16.2 27.2 20.6 25.2C24.2 23.5 25 18 22.3 12.8C20.5 9.2 19.5 5.8 17 3Z" fill="${main}"/>
      </svg>`,
    (main, shadow) => `
      <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M6 22C11.5 21 16.5 17.8 20.5 13C23.5 9.4 25.2 6.8 26.5 4.8C27.2 10.5 25.4 17.5 20.6 22.2C16.2 26.5 10.4 26.8 6 22Z" fill="${shadow}" opacity="0.55" transform="translate(1.5 1.5)"/>
        <path d="M5 21C10.6 20 15.6 16.8 19.6 12C22.6 8.4 24.3 5.8 25.6 3.8C26.3 9.5 24.5 16.5 19.7 21.2C15.3 25.5 9.5 25.8 5 21Z" fill="${main}"/>
      </svg>`,
    (main) => `
      <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M16 27C10.5 23 6 18.2 6.2 12.8C6.4 8.6 9.8 6.4 13 7.4C14.7 7.9 15.8 9.2 16.4 10.8C17.4 8.8 19.3 7.2 21.6 7.5C24.8 7.9 26.4 11 25.6 14.8C24.5 19.8 20.2 23.6 16 27Z" fill="${main}"/>
      </svg>`,
  ];

  const palettes = [
    ["#bfa2c8", "#c2d6e0"],
    ["#b392be", "#c9dae3"],
    ["#c9b1d1", "#bfd3dd"],
    ["#b8cdd8", "#d7c3df"],
    ["#c2d6e0", "#c8afd1"],
    ["#ab89b7", "#c4d6e0"],
  ];

  const count = 68;
  const fragment = document.createDocumentFragment();

  for (let i = 0; i < count; i += 1) {
    const el = document.createElement("span");
    el.className = "petal";

    const [mainColor, shadowColor] = palettes[i % palettes.length];
    const template = petalTemplates[i % petalTemplates.length];
    el.innerHTML = template(mainColor, shadowColor);

    const baseSlot = (i / count) * 98 + 1;
    const jitter = ((i * 29) % 9) - 4;
    const x = Math.max(0.5, Math.min(99, baseSlot + jitter));
    const size = 12 + ((i * 11) % 16);
    const duration = 9 + ((i * 7) % 11);
    const delay = -(((i * 1.73) + (i % 5) * 0.9) % duration);
    const rotStart = (i * 53) % 360;
    const swayMid = (i % 2 === 0 ? 1 : -1) * (14 + ((i * 9) % 26));
    const swayEnd = -swayMid * 0.85;
    const opacity = (0.62 + ((i * 5) % 28) / 100).toFixed(2);
    const staticY = `${3 + ((i * 13) % 38)}%`;

    el.style.setProperty("--petal-x", `${x.toFixed(1)}%`);
    el.style.setProperty("--petal-size", `${size}px`);
    el.style.setProperty("--petal-duration", `${duration}s`);
    el.style.setProperty("--petal-delay", `${delay.toFixed(2)}s`);
    el.style.setProperty("--rot-start", `${rotStart}deg`);
    el.style.setProperty("--sway-mid", `${swayMid}px`);
    el.style.setProperty("--sway-end", `${swayEnd.toFixed(1)}px`);
    el.style.setProperty("--petal-opacity", opacity);
    el.style.setProperty("--static-y", staticY);

    fragment.appendChild(el);
  }

  layer.replaceChildren(fragment);
}

function getSourceDisplayName(sourceId) {
  if (sourceId === "all") return "Todas as fontes";
  const found = state.sources.find((s) => s.id === sourceId);
  return found ? found.name : sourceId;
}

function getSourceIconMarkup(sourceId, fallbackBadge, wrapperClass = "source-card-icon") {
  if (sourceId === "linkedin") {
    return `
      <span class="${wrapperClass} source-icon-linkedin" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none">
          <rect x="2" y="2" width="20" height="20" rx="4.5" fill="currentColor" />
          <path d="M8.35 10.2H5.9V17.8H8.35V10.2ZM7.12 6.3C6.33 6.3 5.7 6.93 5.7 7.7C5.7 8.48 6.33 9.1 7.12 9.1C7.9 9.1 8.54 8.48 8.54 7.7C8.54 6.93 7.9 6.3 7.12 6.3ZM18.1 13.26C18.1 11.08 16.94 9.95 15.1 9.95C13.88 9.95 13.22 10.62 12.88 11.14V10.2H10.45C10.48 10.86 10.45 17.8 10.45 17.8H12.88V13.56C12.88 13.32 12.9 13.09 12.97 12.92C13.16 12.45 13.6 11.97 14.34 11.97C15.3 11.97 15.72 12.7 15.72 13.76V17.8H18.15V13.26H18.1Z" fill="#ffffff" />
        </svg>
      </span>`;
  }
  if (sourceId === "indeed") {
    return `
      <span class="${wrapperClass} source-icon-indeed" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="currentColor">
          <circle cx="12.6" cy="5.6" r="2.25" />
          <path d="M11 10.2H14.2V20.1C14.2 20.58 13.82 20.95 13.35 20.95H11.85C11.38 20.95 11 20.58 11 20.1V10.2Z" />
          <path d="M7.6 10.7C8.1 7.2 11.1 4.5 14.7 4.5C15.9 4.5 16.9 4.8 17.7 5.3C16.7 5.5 15.7 6 14.9 6.6C12.2 6.3 9.8 8 8.7 11C8.5 11.5 7.5 11.3 7.6 10.7Z" opacity="0.86" />
        </svg>
      </span>`;
  }
  if (sourceId === "inhire") {
    return `
      <span class="${wrapperClass} source-icon-inhire" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="currentColor">
          <rect x="3.4" y="5.8" width="3.3" height="12.4" rx="1" />
          <path d="M9.6 5.8H12.9V10.6H17.3V5.8H20.6V18.2H17.3V13.4H12.9V18.2H9.6V5.8Z" />
        </svg>
      </span>`;
  }
  return `
    <span class="${wrapperClass} source-icon-fallback" aria-hidden="true">
      ${escapeHtml(fallbackBadge || "SRC")}
    </span>`;
}

function getSelectedSourcesList() {
  return state.sources
    .map((s) => s.id)
    .filter((id) => state.selectedSources.has(id));
}

async function loadSources() {
  const data = await fetchJSON("/api/sources");
  state.sources = data.sources || [];
  state.sourceTotals = data.totals || { total: 0, new: 0 };

  if (!state.selectedInitialized) {
    state.selectedSources = new Set(state.sources.map((s) => s.id));
    state.selectedInitialized = true;
  } else {
    const validIds = new Set(state.sources.map((s) => s.id));
    state.selectedSources = new Set(
      [...state.selectedSources].filter((id) => validIds.has(id))
    );
  }

  if (
    state.filterSource !== "all" &&
    !state.sources.some((s) => s.id === state.filterSource)
  ) {
    state.filterSource = "all";
  }

  const hasInhire = state.sources.some((s) => s.id === "inhire");
  document
    .getElementById("toggleInhirePanelBtn")
    .classList.toggle("hidden", !hasInhire);

  document.getElementById("curationTotalCount").textContent =
    state.sourceTotals.total ?? 0;

  renderSourceSelectorCards();
  renderSourceFilterBar();
}

function renderSourceSelectorCards() {
  const grid = document.getElementById("sourceSelectorGrid");
  if (!grid) return;

  grid.innerHTML = state.sources
    .map((src) => {
      const isSelected = state.selectedSources.has(src.id);
      const isRunning = state.activeScanSources.includes(src.id);
      const classes = [
        "source-select-card",
        isSelected ? "is-selected" : "",
        isRunning ? "is-running" : "",
      ]
        .filter(Boolean)
        .join(" ");

      const badgeContent = isRunning
        ? '<span class="mini-spinner mini-spinner-xs"></span>'
        : isSelected
          ? `<svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12" /></svg>`
          : "";

      const lastRunTitle = src.last_official_run
        ? `Última busca oficial: ${formatDateTimeBR(src.last_official_run.window_end)}`
        : "Nenhuma busca oficial ainda (últimas 72h na 1ª busca)";

      return `
        <button
          type="button"
          class="${classes}"
          data-select-source="${escapeHtml(src.id)}"
          aria-pressed="${isSelected ? "true" : "false"}"
          title="${escapeHtml(src.name)} — ${escapeHtml(lastRunTitle)}"
          ${state.isExtracting ? "disabled" : ""}
        >
          <span class="source-check-badge" aria-hidden="true">${badgeContent}</span>
          ${getSourceIconMarkup(src.id, src.badge, "source-card-icon")}
          <span class="source-card-name">${escapeHtml(src.name)}</span>
        </button>`;
    })
    .join("");

  updateSelectedSourcesFooter();
}

function updateSelectedSourcesFooter() {
  const selected = getSelectedSourcesList();
  const total = state.sources.length;
  const countEl = document.getElementById("selectedSourcesCount");
  const toggleBtn = document.getElementById("toggleAllSourcesBtn");
  const runBtn = document.getElementById("runScanBtn");

  if (selected.length === 0) {
    countEl.textContent = "Nenhuma fonte selecionada";
  } else if (selected.length === 1) {
    countEl.textContent = "1 fonte selecionada";
  } else {
    countEl.textContent = `${selected.length} fontes selecionadas`;
  }

  const allSelected = total > 0 && selected.length === total;
  toggleBtn.textContent = allSelected ? "Desmarcar todas" : "Selecionar todas";
  toggleBtn.disabled = state.isExtracting || total === 0;

  if (!state.isExtracting) {
    runBtn.disabled = selected.length === 0;
  }
}

function renderSourceFilterBar() {
  const bar = document.getElementById("sourceFilterBar");
  if (!bar) return;

  const pills = [
    {
      id: "all",
      name: "Todas as fontes",
      count: state.sourceTotals.total ?? 0,
      badge: "ALL",
      showIcon: false,
    },
    ...state.sources.map((src) => ({
      id: src.id,
      name: src.name,
      count: src.counts?.total ?? 0,
      badge: src.badge,
      showIcon: true,
    })),
  ];

  bar.innerHTML = pills
    .map((p) => {
      const isActive = p.id === state.filterSource;
      const iconHtml = p.showIcon
        ? getSourceIconMarkup(p.id, p.badge, "source-filter-mini-icon")
        : "";
      return `
        <button
          type="button"
          class="source-filter-pill ${isActive ? "active" : ""}"
          data-filter-source="${escapeHtml(p.id)}"
          aria-pressed="${isActive ? "true" : "false"}"
        >
          ${iconHtml}
          <span>${escapeHtml(p.name)}</span>
          <span class="source-filter-count">${p.count}</span>
        </button>`;
    })
    .join("");
}

async function loadInhireTenants() {
  try {
    const data = await fetchJSON("/api/inhire/tenants");
    const tenants = data.tenants || [];
    document.getElementById("inhireTenantsTitle").textContent =
      `Empresas monitoradas no InHire (${tenants.length})`;
    const list = document.getElementById("inhireTenantsList");
    list.innerHTML = tenants
      .map(
        (t) => `
        <span class="tenant-chip">
          <span>${escapeHtml(t.display_name || t.slug)}</span>
          <button type="button" title="Remover ${escapeHtml(t.slug)}" data-remove-tenant="${escapeHtml(t.slug)}">×</button>
        </span>`
      )
      .join("");
  } catch (err) {
    console.error(err);
  }
}

async function addInhireTenant() {
  const input = document.getElementById("inhireTenantInput");
  const btn = document.getElementById("addInhireTenantBtn");
  const value = input.value.trim();
  if (!value) return;

  btn.disabled = true;
  btn.textContent = "Validando...";
  try {
    const res = await fetchJSON("/api/inhire/tenants", {
      method: "POST",
      body: JSON.stringify({ slug: value }),
    });
    input.value = "";
    await loadInhireTenants();
    showToast(
      `Empresa "${res.tenant.display_name}" adicionada (${res.active_jobs_count} vagas abertas)!`
    );
  } catch (err) {
    showToast(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Adicionar empresa";
  }
}

async function removeInhireTenant(slug) {
  try {
    await fetchJSON(`/api/inhire/tenants/${encodeURIComponent(slug)}`, { method: "DELETE" });
    await loadInhireTenants();
    showToast(`Empresa "${slug}" removida do monitoramento.`);
  } catch (err) {
    showToast(err.message);
  }
}

async function loadStats() {
  const data = await fetchJSON("/api/stats?source=all");
  const stats = data.jobs;
  const approvedCount = stats.by_status.approved || 0;

  document.getElementById("statTotal").textContent = formatTwoDigits(stats.total || 0);
  document.getElementById("statNew").textContent = formatTwoDigits(stats.by_status.new || 0);
  document.getElementById("statApproved").textContent = formatTwoDigits(approvedCount);
  document.getElementById("threadApprovedBadge").textContent = String(approvedCount);

  return data.scan;
}

async function loadRuns() {
  const data = await fetchJSON("/api/runs?limit=30&source=all");
  state.runs = data.runs;

  const filterRun = document.getElementById("filterRun");
  const currentVal = filterRun.value;
  filterRun.innerHTML = '<option value="">Todas as varreduras</option>';
  for (const run of state.runs) {
    const opt = document.createElement("option");
    opt.value = run.id;
    const srcTag = (run.sources || []).join("+");
    opt.textContent = `#${run.id} (${srcTag}) · ${formatDateTimeBR(run.window_end)} (${run.total_new} novas)`;
    filterRun.appendChild(opt);
  }
  filterRun.value = currentVal;

  const tbody = document.getElementById("runsTableBody");
  if (!state.runs.length) {
    tbody.innerHTML =
      '<tr><td colspan="9" class="muted">Nenhuma varredura realizada ainda.</td></tr>';
    return;
  }
  tbody.innerHTML = state.runs
    .map(
      (r) => `
      <tr>
        <td>#${r.id}</td>
        <td>${escapeHtml((r.sources || []).join(", "))}</td>
        <td>${escapeHtml(r.window_label)}</td>
        <td>${r.is_official ? "Sim" : "Teste"}</td>
        <td>${escapeHtml(r.status)}</td>
        <td>${r.total_fetched}</td>
        <td><strong>${r.total_new}</strong></td>
        <td>${r.total_duplicates}</td>
        <td>${r.total_filtered_out}</td>
      </tr>`
    )
    .join("");
}

function currentFilterParams() {
  const params = new URLSearchParams();
  params.set("source", state.filterSource);
  params.set("level", document.getElementById("filterLevel").value);
  params.set("work_mode", document.getElementById("filterMode").value);
  params.set("status", document.getElementById("filterStatus").value);
  const runId = document.getElementById("filterRun").value;
  if (runId) params.set("run_id", runId);
  const search = document.getElementById("searchInput").value.trim();
  if (search) params.set("search", search);
  return params;
}

function updateExportLink() {
  const params = currentFilterParams();
  document.getElementById("exportCsvBtn").href = `/api/jobs/export.csv?${params.toString()}`;
}

async function loadJobs() {
  updateExportLink();

  // Enquanto houver extração em andamento, mantém as vagas ocultas até TODOS os sites terminarem
  if (state.isExtracting) {
    renderExtractionState();
    return;
  }

  const params = currentFilterParams();
  const data = await fetchJSON(`/api/jobs?${params.toString()}`);
  state.jobs = data.jobs;

  const sourceLabel = getSourceDisplayName(state.filterSource);
  document.getElementById("resultsCount").textContent =
    state.filterSource === "all"
      ? `${data.count} ${data.count === 1 ? "vaga" : "vagas"}`
      : `${data.count} ${data.count === 1 ? "vaga" : "vagas"} em ${sourceLabel}`;

  renderJobs();
}

function renderJobs() {
  const list = document.getElementById("jobsList");
  if (state.isExtracting) {
    return;
  }

  if (!state.jobs.length) {
    const sourceLabel = getSourceDisplayName(state.filterSource);
    const scopeText =
      state.filterSource === "all" ? "com os filtros atuais" : `em ${sourceLabel} com os filtros atuais`;
    list.innerHTML = `
      <div class="empty-state">
        <p><strong>Nenhuma vaga encontrada ${escapeHtml(scopeText)}.</strong></p>
        <p>Selecione as fontes acima e clique em <em>"Buscar vagas"</em> ou ajuste os filtros.</p>
      </div>`;
    return;
  }

  list.innerHTML = state.jobs
    .map((job) => {
      const charCount = twitterCharLength(job.tweet_text);
      const overClass = charCount > 280 ? "over" : "";
      const tagsHtml = (job.tech_tags || [])
        .map((t) => `<span class="tech-tag">${escapeHtml(t)}</span>`)
        .join("");
      const publishedInfo = job.published_raw || formatDateTimeBR(job.published_at);
      const xIntent = `https://twitter.com/intent/tweet?text=${encodeURIComponent(job.tweet_text)}`;
      const srcClass = `pill-source-${job.source}`;

      return `
        <article class="job-card status-${job.status}" data-id="${job.id}">
          <div class="job-badges">
            <span class="pill pill-${job.level}">${LEVEL_LABELS[job.level] || job.level}</span>
            <span class="pill pill-${job.work_mode}">${MODE_LABELS[job.work_mode] || job.work_mode}</span>
            <span class="pill ${srcClass}">${escapeHtml(job.source)}</span>
            <span class="pill pill-muted">${STATUS_LABELS[job.status] || job.status}</span>
          </div>

          <h3 class="job-title">
            <a href="${escapeHtml(job.url)}" target="_blank" rel="noopener noreferrer">
              ${escapeHtml(job.title)}
            </a>
          </h3>

          <div class="job-meta">
            <span>🏢 ${escapeHtml(job.company)}</span>
            <span>📍 ${escapeHtml(job.location)}</span>
            <span>🕒 ${escapeHtml(publishedInfo)}</span>
          </div>

          ${tagsHtml ? `<div class="tech-tags">${tagsHtml}</div>` : ""}

          <div class="tweet-box">
            <textarea class="tweet-textarea" data-id="${job.id}">${escapeHtml(job.tweet_text)}</textarea>
            <div class="tweet-meta-row">
              <span class="char-counter ${overClass}" data-counter="${job.id}">${charCount} / 280 chars</span>
              <div class="action-group">
                <button class="btn btn-ghost btn-sm" data-action="save-text" data-id="${job.id}">Salvar texto</button>
                <button class="btn btn-ghost btn-sm" data-action="regen" data-id="${job.id}">Regenerar</button>
              </div>
            </div>
          </div>

          <div class="card-actions">
            <div class="action-group">
              <button class="btn btn-primary btn-sm" data-action="copy" data-id="${job.id}">Copiar Tweet</button>
              <a class="btn btn-ghost btn-sm" data-x-link="${job.id}" href="${xIntent}" target="_blank" rel="noopener noreferrer">Abrir no X</a>
            </div>
            <div class="action-group">
              <button class="btn btn-purple btn-sm" data-action="status" data-status="approved" data-id="${job.id}">Aprovar</button>
              <button class="btn btn-danger btn-sm" data-action="status" data-status="ignored" data-id="${job.id}">Ignorar</button>
            </div>
          </div>
        </article>`;
    })
    .join("");
}

function renderExtractionState() {
  const loadingSection = document.getElementById("extractionLoadingState");
  const jobsList = document.getElementById("jobsList");
  const resultsHeader = document.getElementById("resultsHeader");
  const runBtn = document.getElementById("runScanBtn");
  const runBtnLabel = document.getElementById("runScanBtnLabel");
  const progressContainer = document.getElementById("extractionSourcesProgress");

  if (state.isExtracting) {
    loadingSection.classList.remove("hidden");
    jobsList.classList.add("hidden");
    resultsHeader.classList.add("hidden");
    runBtn.disabled = true;
    runBtnLabel.textContent = "Buscando vagas...";

    const trackedSources = state.batchSources.length
      ? state.batchSources
      : state.activeScanSources;

    progressContainer.innerHTML = trackedSources
      .map((srcId) => {
        const st = state.scanBySource[srcId];
        const isRunning = state.activeScanSources.includes(srcId) || Boolean(st?.running);
        const hasError = !isRunning && Boolean(st?.last_error);
        const isDone = !isRunning && !hasError;
        const chipClass = hasError ? "is-error" : isDone ? "is-done" : "";

        const statusIndicator = isRunning
          ? '<span class="mini-spinner"></span>'
          : hasError
            ? '<span aria-hidden="true">⚠</span>'
            : '<span aria-hidden="true">✓</span>';

        const statusText = isRunning
          ? st?.progress || "Extraindo..."
          : hasError
            ? st.last_error
            : "Concluído";

        return `
          <div class="extraction-source-chip ${chipClass}">
            ${statusIndicator}
            <strong>${escapeHtml(getSourceDisplayName(srcId))}</strong>
            <span class="extraction-chip-status" title="${escapeHtml(statusText)}">${escapeHtml(statusText)}</span>
          </div>`;
      })
      .join("");
  } else {
    loadingSection.classList.add("hidden");
    jobsList.classList.remove("hidden");
    resultsHeader.classList.remove("hidden");
    runBtnLabel.textContent = "Buscar vagas";
    runBtn.disabled = getSelectedSourcesList().length === 0;
  }

  renderSourceSelectorCards();
}

function applyScanSnapshot(scan) {
  if (!scan) return;
  state.lastScanSnapshot = scan;
  state.scanBySource = scan.by_source && typeof scan.by_source === "object" ? scan.by_source : {};
  state.activeScanSources = Array.isArray(scan.active_sources) ? scan.active_sources : [];
}

function startPollingScan() {
  if (state.pollingTimer) return;

  state.pollingTimer = setInterval(async () => {
    try {
      const scan = await fetchJSON("/api/scan/status?source=all");
      applyScanSnapshot(scan);

      const stillRunning = Boolean(scan.running) || state.activeScanSources.length > 0;
      if (stillRunning) {
        state.isExtracting = true;
        for (const srcId of state.activeScanSources) {
          if (!state.batchSources.includes(srcId)) {
            state.batchSources.push(srcId);
          }
        }
        renderExtractionState();
        return;
      }

      // Todos os sites selecionados terminaram todas as etapas!
      clearInterval(state.pollingTimer);
      state.pollingTimer = null;

      const finishedBatch = [...state.batchSources];
      const bySource = state.scanBySource || {};

      // Carrega todos os dados consolidados antes de liberar a exibição das vagas
      await Promise.all([loadSources(), loadStats(), loadRuns()]);

      state.isExtracting = false;
      state.batchSources = [];
      renderExtractionState();

      await loadJobs();
      if (state.threadMode) {
        await loadThreadPreview();
      }

      const errors = finishedBatch
        .filter((id) => bySource[id]?.last_error)
        .map((id) => `${getSourceDisplayName(id)}: ${bySource[id].last_error}`);

      if (errors.length > 0) {
        showToast(`Extração finalizada com aviso — ${errors.join(" · ")}`);
      } else {
        showToast("Extração concluída em todas as fontes selecionadas!");
      }
    } catch (err) {
      console.error(err);
    }
  }, 1500);
}

async function triggerScan() {
  const selected = getSelectedSourcesList();
  if (!selected.length) {
    showToast("Selecione pelo menos uma fonte para buscar.");
    return;
  }

  const mode = document.getElementById("scanModeSelect").value;
  const customHours = parseFloat(document.getElementById("customHoursInput").value) || null;
  const pages = parseInt(document.getElementById("pagesPerQuerySelect").value, 10) || 2;
  const isOfficial = document.getElementById("isOfficialCheckbox").checked;

  // Ativa imediatamente o carregamento global e oculta a lista até todos terminarem
  state.isExtracting = true;
  state.batchSources = [...selected];
  state.activeScanSources = [...selected];
  renderExtractionState();

  try {
    const res = await fetchJSON("/api/scan", {
      method: "POST",
      body: JSON.stringify({
        mode,
        custom_hours: mode === "custom" ? customHours : null,
        is_official: isOfficial,
        sources: selected,
        pages_per_query: pages,
        fetch_details: true,
      }),
    });

    applyScanSnapshot(res.scan);
    renderExtractionState();

    const names = selected.map(getSourceDisplayName).join(", ");
    showToast(`Busca iniciada em: ${names}`);
    startPollingScan();
  } catch (err) {
    showToast(err.message);
    try {
      const scan = await fetchJSON("/api/scan/status?source=all");
      applyScanSnapshot(scan);
      const stillRunning = Boolean(scan.running) || state.activeScanSources.length > 0;
      state.isExtracting = stillRunning;
      if (!stillRunning) {
        state.batchSources = [];
      } else {
        startPollingScan();
      }
    } catch {
      state.isExtracting = false;
      state.batchSources = [];
    }
    renderExtractionState();
  }
}

async function selectFilterSource(sourceId) {
  if (state.filterSource === sourceId) return;
  state.filterSource = sourceId;
  renderSourceFilterBar();
  await loadJobs();
  if (state.threadMode) {
    await loadThreadPreview();
  }
}

async function handleCardClick(e) {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const jobId = Number(btn.dataset.id);
  const action = btn.dataset.action;
  const textarea = document.querySelector(`textarea[data-id="${jobId}"]`);

  try {
    if (action === "copy") {
      await navigator.clipboard.writeText(textarea.value);
      showToast("Tweet copiado para a área de transferência!");
      return;
    }

    if (action === "save-text") {
      await fetchJSON(`/api/jobs/${jobId}`, {
        method: "PATCH",
        body: JSON.stringify({ tweet_text: textarea.value }),
      });
      showToast("Texto do tweet salvo!");
      return;
    }

    if (action === "regen") {
      const res = await fetchJSON(`/api/jobs/${jobId}/regenerate-tweet`, { method: "POST" });
      textarea.value = res.job.tweet_text;
      updateTextareaCounter(jobId, res.job.tweet_text);
      showToast("Tweet regenerado!");
      return;
    }

    if (action === "status") {
      const newStatus = btn.dataset.status;
      await fetchJSON(`/api/jobs/${jobId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: newStatus, tweet_text: textarea.value }),
      });
      showToast(`Vaga marcada como "${STATUS_LABELS[newStatus]}"!`);
      const refreshes = [loadSources(), loadStats(), loadJobs()];
      if (state.threadMode) {
        refreshes.push(loadThreadPreview());
      }
      await Promise.all(refreshes);
    }
  } catch (err) {
    showToast(err.message);
  }
}

function updateTextareaCounter(jobId, text) {
  const count = twitterCharLength(text);
  const counterEl = document.querySelector(`[data-counter="${jobId}"]`);
  if (counterEl) {
    counterEl.textContent = `${count} / 280 chars`;
    counterEl.classList.toggle("over", count > 280);
  }
  const xLink = document.querySelector(`[data-x-link="${jobId}"]`);
  if (xLink) {
    xLink.href = `https://twitter.com/intent/tweet?text=${encodeURIComponent(text)}`;
  }
}

function setThreadMode(isOpen) {
  state.threadMode = isOpen;
  document.getElementById("threadSection").classList.toggle("hidden", !isOpen);
  document.getElementById("exitThreadBtn").classList.toggle("hidden", !isOpen);
  document.getElementById("scanPanel").classList.toggle("hidden", isOpen);
  if (isOpen) {
    document.getElementById("inhireTenantsSection").classList.add("hidden");
    document.getElementById("runsSection").classList.add("hidden");
  }
}

async function clearJobs() {
  const label =
    state.filterSource === "all"
      ? "todas as fontes"
      : getSourceDisplayName(state.filterSource);
  if (!window.confirm(`Limpar todas as vagas coletadas de ${label}?`)) {
    return;
  }

  const btn = document.getElementById("clearJobsBtn");
  btn.disabled = true;
  try {
    const res = await fetchJSON(
      `/api/jobs?source=${encodeURIComponent(state.filterSource)}`,
      { method: "DELETE" }
    );
    await Promise.all([loadSources(), loadStats(), loadJobs()]);
    if (res.deleted_count > 0) {
      showToast(
        `${res.deleted_count} ${res.deleted_count === 1 ? "vaga limpa" : "vagas limpas"}!`
      );
    } else {
      showToast("Nenhuma vaga para limpar.");
    }
  } catch (err) {
    showToast(err.message);
  } finally {
    btn.disabled = false;
  }
}

async function clearApprovedJobs() {
  const btn = document.getElementById("clearApprovedBtn");
  btn.disabled = true;
  try {
    const res = await fetchJSON(
      `/api/jobs/clear-approved?source=${encodeURIComponent(state.filterSource)}`,
      { method: "POST" }
    );
    await Promise.all([loadSources(), loadStats(), loadJobs(), loadThreadPreview()]);
    if (res.cleared_count > 0) {
      showToast(
        `${res.cleared_count} ${res.cleared_count === 1 ? "aprovação limpa" : "aprovações limpas"}!`
      );
    } else {
      showToast("Nenhuma vaga aprovada para limpar.");
    }
  } catch (err) {
    showToast(err.message);
  } finally {
    btn.disabled = false;
  }
}

async function loadThreadPreview() {
  const params = currentFilterParams();
  params.set("status", document.getElementById("threadStatusSelect").value);

  const data = await fetchJSON(`/api/thread/preview?${params.toString()}`);
  const titleEl = document.getElementById("threadTitle");
  titleEl.textContent = `Thread pronta para o X (${data.total_jobs} vagas em ${data.total_tweets} tweets)`;

  const container = document.getElementById("threadTweetsList");
  if (!data.tweets.length) {
    container.innerHTML =
      '<p class="muted">Nenhuma vaga encontrada para montar a thread. Aprove algumas vagas ou mude o seletor ao lado para "Novas".</p>';
    return;
  }

  container.innerHTML = data.tweets
    .map((t) => {
      const xIntent = `https://twitter.com/intent/tweet?text=${encodeURIComponent(t.text)}`;
      return `
        <div class="thread-card">
          <div class="thread-card-header">
            <strong>Tweet ${t.index} / ${data.total_tweets}</strong>
            <span>${t.char_count} / 280 chars</span>
          </div>
          <textarea data-thread-idx="${t.index}">${escapeHtml(t.text)}</textarea>
          <div class="action-group">
            <button type="button" class="btn btn-primary btn-sm" data-copy-thread="${t.index}">Copiar Tweet ${t.index}</button>
            <a class="btn btn-ghost btn-sm" href="${xIntent}" target="_blank" rel="noopener noreferrer">Abrir no X</a>
          </div>
        </div>`;
    })
    .join("");
}

function bindEvents() {
  // Seleção das fontes para extração (01 · Fontes da Extração)
  document.getElementById("sourceSelectorGrid").addEventListener("click", (e) => {
    if (state.isExtracting) return;
    const card = e.target.closest("button[data-select-source]");
    if (!card) return;
    const srcId = card.dataset.selectSource;
    if (state.selectedSources.has(srcId)) {
      state.selectedSources.delete(srcId);
    } else {
      state.selectedSources.add(srcId);
    }
    renderSourceSelectorCards();
  });

  document.getElementById("toggleAllSourcesBtn").addEventListener("click", () => {
    if (state.isExtracting) return;
    const allSelected =
      state.sources.length > 0 && state.selectedSources.size === state.sources.length;
    if (allSelected) {
      state.selectedSources.clear();
    } else {
      state.selectedSources = new Set(state.sources.map((s) => s.id));
    }
    renderSourceSelectorCards();
  });

  // Painel expansível de empresas InHire
  document.getElementById("toggleInhirePanelBtn").addEventListener("click", () => {
    const panel = document.getElementById("inhireTenantsSection");
    const willShow = panel.classList.contains("hidden");
    panel.classList.toggle("hidden", !willShow);
    if (willShow) {
      loadInhireTenants();
    }
  });
  document.getElementById("closeInhirePanelBtn").addEventListener("click", () => {
    document.getElementById("inhireTenantsSection").classList.add("hidden");
  });

  // Configuração da busca (02 · Configurar Busca)
  document.getElementById("scanModeSelect").addEventListener("change", (e) => {
    const isCustom = e.target.value === "custom";
    document.getElementById("customHoursField").classList.toggle("hidden", !isCustom);
    document
      .querySelector(".config-fields-grid")
      .classList.toggle("has-custom-hours", isCustom);
  });

  document.getElementById("runScanBtn").addEventListener("click", triggerScan);

  // Filtro de fonte na curadoria (mesma tela)
  document.getElementById("sourceFilterBar").addEventListener("click", (e) => {
    const pill = e.target.closest("button[data-filter-source]");
    if (pill) {
      selectFilterSource(pill.dataset.filterSource);
    }
  });

  // Ações de curadoria
  document.getElementById("toggleRunsBtn").addEventListener("click", () => {
    document.getElementById("runsSection").classList.toggle("hidden");
  });
  document.getElementById("closeRunsBtn").addEventListener("click", () => {
    document.getElementById("runsSection").classList.add("hidden");
  });

  document.getElementById("openThreadBtn").addEventListener("click", async () => {
    setThreadMode(true);
    await loadThreadPreview();
  });
  document.getElementById("exitThreadBtn").addEventListener("click", () => {
    setThreadMode(false);
  });

  document.getElementById("clearJobsBtn").addEventListener("click", clearJobs);
  document.getElementById("clearApprovedBtn").addEventListener("click", clearApprovedJobs);
  document.getElementById("threadStatusSelect").addEventListener("change", loadThreadPreview);
  document.getElementById("threadTweetsList").addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-copy-thread]");
    if (!btn) return;
    const idx = btn.dataset.copyThread;
    const ta = document.querySelector(`textarea[data-thread-idx="${idx}"]`);
    if (ta) {
      await navigator.clipboard.writeText(ta.value);
      showToast(`Tweet ${idx} da thread copiado!`);
    }
  });

  // Empresas InHire
  document.getElementById("toggleTenantsListBtn").addEventListener("click", (e) => {
    const list = document.getElementById("inhireTenantsList");
    const isHidden = list.classList.toggle("hidden");
    e.target.textContent = isHidden ? "Mostrar empresas" : "Ocultar empresas";
  });
  document.getElementById("addInhireTenantBtn").addEventListener("click", addInhireTenant);
  document.getElementById("inhireTenantInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") addInhireTenant();
  });
  document.getElementById("inhireTenantsList").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-remove-tenant]");
    if (btn) removeInhireTenant(btn.dataset.removeTenant);
  });

  // Filtros avançados
  let searchDebounce = null;
  document.getElementById("searchInput").addEventListener("input", () => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(loadJobs, 250);
  });

  for (const id of ["filterLevel", "filterMode", "filterStatus", "filterRun"]) {
    document.getElementById(id).addEventListener("change", loadJobs);
  }

  // Cards de vagas
  const jobsList = document.getElementById("jobsList");
  jobsList.addEventListener("click", handleCardClick);
  jobsList.addEventListener("input", (e) => {
    if (e.target.matches("textarea.tweet-textarea")) {
      updateTextareaCounter(Number(e.target.dataset.id), e.target.value);
    }
  });
}

async function init() {
  initFallingPetals();
  bindEvents();
  await loadSources();
  const [scan] = await Promise.all([loadStats(), loadRuns()]);
  applyScanSnapshot(scan);

  const stillRunning = Boolean(scan?.running) || state.activeScanSources.length > 0;
  if (stillRunning) {
    state.isExtracting = true;
    state.batchSources = [...state.activeScanSources];
    renderExtractionState();
    startPollingScan();
  } else {
    renderExtractionState();
    await loadJobs();
  }
}

init();
