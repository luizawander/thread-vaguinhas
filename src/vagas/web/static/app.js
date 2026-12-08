const state = {
  activeSource: "linkedin",
  sources: [],
  sourceTotals: { total: 0, new: 0 },
  jobs: [],
  runs: [],
  pollingTimer: null,
  threadMode: false,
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

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.add("hidden"), 2800);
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

  // Formas orgânicas de pétalas/folhinhas fiéis à capa da Thread de Vaguinhas (lilás + azul pastel)
  const petalTemplates = [
    // Pétala gota com sombra azulada (duo-tone como na capa)
    (main, shadow) => `
      <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M18 4C11 6 7 13 9 20C10.8 25.5 17 28 21.5 26C25 24.4 25.8 18.8 23.2 13.5C21.5 10 20.5 6.5 18 4Z" fill="${shadow}" opacity="0.65" transform="translate(2 1.5)"/>
        <path d="M17 3C10.2 5.4 6.4 12.2 8.4 19.2C10.2 24.8 16.2 27.2 20.6 25.2C24.2 23.5 25 18 22.3 12.8C20.5 9.2 19.5 5.8 17 3Z" fill="${main}"/>
      </svg>`,
    // Folhinha curvada delicada
    (main, shadow) => `
      <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M6 22C11.5 21 16.5 17.8 20.5 13C23.5 9.4 25.2 6.8 26.5 4.8C27.2 10.5 25.4 17.5 20.6 22.2C16.2 26.5 10.4 26.8 6 22Z" fill="${shadow}" opacity="0.55" transform="translate(1.5 1.5)"/>
        <path d="M5 21C10.6 20 15.6 16.8 19.6 12C22.6 8.4 24.3 5.8 25.6 3.8C26.3 9.5 24.5 16.5 19.7 21.2C15.3 25.5 9.5 25.8 5 21Z" fill="${main}"/>
      </svg>`,
    // Pétala coração suave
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

    // Distribuição densa e orgânica por toda a largura superior
    const baseSlot = (i / count) * 98 + 1;
    const jitter = ((i * 29) % 9) - 4;
    const x = Math.max(0.5, Math.min(99, baseSlot + jitter));
    const size = 12 + ((i * 11) % 16); // 12px a 27px
    const duration = 9 + ((i * 7) % 11); // 9s a 19s
    const delay = -(((i * 1.73) + (i % 5) * 0.9) % duration); // já começa bem povoado ao abrir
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

function getActiveSourceObj() {
  if (state.activeSource === "all") {
    return {
      id: "all",
      name: "Todas as fontes",
      description: "Visão consolidada de todos os sites cadastrados",
      badge: "ALL",
      color: "#694671",
    };
  }
  return (
    state.sources.find((s) => s.id === state.activeSource) || {
      id: state.activeSource,
      name: state.activeSource,
      description: "",
      badge: "SRC",
      color: "#1d9bf0",
    }
  );
}

async function loadSources() {
  const data = await fetchJSON("/api/sources");
  state.sources = data.sources || [];
  state.sourceTotals = data.totals || { total: 0, new: 0 };

  if (
    state.activeSource !== "all" &&
    !state.sources.some((s) => s.id === state.activeSource) &&
    state.sources.length
  ) {
    state.activeSource = state.sources[0].id;
  }

  renderSourceTabs();
  updateActiveSourceHeader();
}

function getSourceIconMarkup(sourceId, fallbackBadge) {
  if (sourceId === "linkedin") {
    return `
      <span class="tab-icon-svg" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="currentColor">
          <path d="M6.94 8.5H3.56V19.5H6.94V8.5ZM5.25 3.5C4.14 3.5 3.25 4.39 3.25 5.5C3.25 6.6 4.14 7.5 5.25 7.5C6.35 7.5 7.25 6.6 7.25 5.5C7.25 4.39 6.35 3.5 5.25 3.5ZM20.45 12.92C20.45 9.88 18.83 8.22 16.28 8.22C14.57 8.22 13.66 9.16 13.2 9.88V8.5H9.83C9.88 9.4 9.83 19.5 9.83 19.5H13.2V13.36C13.2 13.02 13.23 12.69 13.33 12.45C13.6 11.79 14.21 11.1 15.25 11.1C16.59 11.1 17.19 12.12 17.19 13.61V19.5H20.56V12.92H20.45Z"/>
        </svg>
      </span>`;
  }
  if (sourceId === "indeed") {
    return `
      <span class="tab-icon-svg" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="currentColor">
          <circle cx="12.6" cy="5.4" r="2.3" />
          <path d="M11 10.1H14.2V20.2C14.2 20.65 13.84 21 13.4 21H11.8C11.36 21 11 20.65 11 20.2V10.1Z" />
          <path d="M7.6 10.6C8.1 7.1 11.1 4.4 14.7 4.4C15.9 4.4 16.9 4.7 17.7 5.2C16.7 5.4 15.7 5.9 14.9 6.5C12.2 6.2 9.8 7.9 8.7 10.9C8.5 11.4 7.5 11.2 7.6 10.6Z" opacity="0.82" />
        </svg>
      </span>`;
  }
  if (sourceId === "inhire") {
    return `
      <span class="tab-icon-svg" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="currentColor">
          <rect x="4" y="6" width="3.2" height="12" rx="1.2" />
          <path d="M10.2 6H13.4V10.6H16.8V6H20V18H16.8V13.4H13.4V18H10.2V6Z" />
        </svg>
      </span>`;
  }
  if (sourceId === "all") {
    return `
      <span class="tab-icon-svg" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <rect x="3.5" y="3.5" width="7" height="7" rx="1.8" />
          <rect x="13.5" y="3.5" width="7" height="7" rx="1.8" />
          <rect x="3.5" y="13.5" width="7" height="7" rx="1.8" />
          <rect x="13.5" y="13.5" width="7" height="7" rx="1.8" />
        </svg>
      </span>`;
  }
  return `<span class="tab-icon-fallback" aria-hidden="true">${escapeHtml(fallbackBadge || "SRC")}</span>`;
}

function renderSourceTabs() {
  const nav = document.getElementById("sourceTabs");
  const tabs = [
    ...state.sources.map((src) => ({
      id: src.id,
      name: src.name,
      badge: src.badge,
      color: src.color,
    })),
    {
      id: "all",
      name: "Todas as fontes",
      badge: "ALL",
      color: "#694671",
    },
  ];

  nav.innerHTML = tabs
    .map((t) => {
      const activeClass = t.id === state.activeSource ? "active" : "";
      return `
        <button
          type="button"
          class="source-tab ${activeClass}"
          data-source="${escapeHtml(t.id)}"
          style="--tab-color: ${escapeHtml(t.color)}"
          title="${escapeHtml(t.name)}"
          aria-label="${escapeHtml(t.name)}"
          aria-pressed="${t.id === state.activeSource ? "true" : "false"}"
        >
          ${getSourceIconMarkup(t.id, t.badge)}
        </button>`;
    })
    .join("");
}

function updateActiveSourceHeader() {
  const src = getActiveSourceObj();
  const badgeEl = document.getElementById("activeSourceBadge");
  badgeEl.textContent =
    src.id === "all" ? "Modo consolidado: Todas as fontes" : `Fonte ativa: ${src.name}`;

  const totalCount =
    src.id === "all"
      ? (state.sourceTotals.total ?? 0)
      : (src.counts?.total ?? 0);
  const countBadgeEl = document.getElementById("sourceJobsCountBadge");
  if (countBadgeEl) {
    countBadgeEl.textContent =
      `${totalCount} ${totalCount === 1 ? "vaga achada" : "vagas achadas"}`;
  }

  document.getElementById("activeSourceDesc").textContent = src.description || "";
  document.getElementById("runsSectionTitle").textContent =
    src.id === "all"
      ? "Histórico de Varreduras (Todas as fontes)"
      : `Histórico de Varreduras · ${src.name}`;

  const runBtn = document.getElementById("runScanBtn");
  if (!runBtn.disabled) {
    runBtn.textContent =
      src.id === "all" ? "Buscar em todas as fontes" : `Buscar no ${src.name}`;
  }

  const inhireSection = document.getElementById("inhireTenantsSection");
  const isInhire = src.id === "inhire" && !state.threadMode;
  inhireSection.classList.toggle("hidden", !isInhire);
  if (isInhire) {
    loadInhireTenants();
  }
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

async function selectSource(sourceId) {
  if (state.activeSource === sourceId) return;
  state.activeSource = sourceId;
  document.getElementById("filterRun").value = "";
  renderSourceTabs();
  updateActiveSourceHeader();
  await Promise.all([loadWindowPreview(), loadStats(), loadRuns(), loadJobs()]);
}

async function loadWindowPreview() {
  const mode = document.getElementById("scanModeSelect").value;
  const hours = document.getElementById("customHoursInput").value;
  const params = new URLSearchParams({ mode, source: state.activeSource });
  if (mode === "custom" && hours) params.set("custom_hours", hours);

  const data = await fetchJSON(`/api/window/preview?${params.toString()}`);
  const win = data.window;
  document.getElementById("windowPreviewText").textContent = win.label;

  const last = data.last_official_run;
  const lastInfo = document.getElementById("lastRunInfo");
  const src = getActiveSourceObj();
  if (last) {
    lastInfo.textContent =
      `Última busca oficial em ${src.name} (#${last.id}): terminou em ${formatDateTimeBR(last.window_end)} ` +
      `· ${last.total_new} novas vagas`;
  } else {
    lastInfo.textContent =
      `Nenhuma busca oficial registrada ainda para ${src.name} — usando as últimas 72h como janela inicial.`;
  }
}

async function loadStats() {
  const data = await fetchJSON(`/api/stats?source=${encodeURIComponent(state.activeSource)}`);
  const stats = data.jobs;
  document.getElementById("statTotal").textContent = stats.total || 0;
  document.getElementById("statNew").textContent = stats.by_status.new || 0;
  document.getElementById("statApproved").textContent = stats.by_status.approved || 0;
  updateScanUI(data.scan);
}

async function loadRuns() {
  const data = await fetchJSON(
    `/api/runs?limit=25&source=${encodeURIComponent(state.activeSource)}`
  );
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
      '<tr><td colspan="9" class="muted">Nenhuma varredura realizada ainda para esta fonte.</td></tr>';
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
  params.set("source", state.activeSource);
  params.set("level", document.getElementById("filterLevel").value);
  params.set("work_mode", document.getElementById("filterMode").value);
  params.set("status", document.getElementById("filterStatus").value);
  const runId = document.getElementById("filterRun").value;
  if (runId) params.set("run_id", runId);
  const search = document.getElementById("searchInput").value.trim();
  if (search) params.set("search", search);
  return params;
}

async function loadJobs() {
  const params = currentFilterParams();
  document.getElementById("exportCsvBtn").href = `/api/jobs/export.csv?${params.toString()}`;

  const data = await fetchJSON(`/api/jobs?${params.toString()}`);
  state.jobs = data.jobs;
  const src = getActiveSourceObj();
  document.getElementById("resultsCount").textContent =
    `${data.count} ${data.count === 1 ? "vaga" : "vagas"} em ${src.name}`;
  renderJobs();
}

function renderJobs() {
  const list = document.getElementById("jobsList");
  const src = getActiveSourceObj();
  if (!state.jobs.length) {
    const actionLabel =
      src.id === "all" ? "Buscar em todas as fontes" : `Buscar no ${src.name}`;
    list.innerHTML = `
      <div class="empty-state">
        <p><strong>Nenhuma vaga encontrada em ${escapeHtml(src.name)} com os filtros atuais.</strong></p>
        <p>Clique em <em>"${escapeHtml(actionLabel)}"</em> para varrer ou ajuste os filtros acima.</p>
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

function updateScanUI(scan) {
  const btn = document.getElementById("runScanBtn");
  const bar = document.getElementById("scanProgressBar");
  const txt = document.getElementById("scanProgressText");
  const src = getActiveSourceObj();

  if (scan.running) {
    btn.disabled = true;
    btn.textContent = "Buscando...";
    bar.classList.remove("hidden");
    txt.textContent = scan.progress || "Executando varredura...";
    startPollingScan();
  } else {
    btn.disabled = false;
    btn.textContent =
      src.id === "all" ? "Buscar em todas as fontes" : `Buscar no ${src.name}`;
    if (scan.progress && scan.progress !== "Ocioso") {
      bar.classList.remove("hidden");
      bar.querySelector(".spinner").classList.add("hidden");
      txt.textContent = scan.progress;
    } else {
      bar.classList.add("hidden");
    }
  }
}

function startPollingScan() {
  if (state.pollingTimer) return;
  const bar = document.getElementById("scanProgressBar");
  bar.querySelector(".spinner").classList.remove("hidden");

  state.pollingTimer = setInterval(async () => {
    try {
      const scan = await fetchJSON("/api/scan/status");
      document.getElementById("scanProgressText").textContent = scan.progress;
      if (!scan.running) {
        clearInterval(state.pollingTimer);
        state.pollingTimer = null;
        updateScanUI(scan);
        await Promise.all([
          loadSources(),
          loadStats(),
          loadRuns(),
          loadWindowPreview(),
          loadJobs(),
        ]);
        showToast(scan.last_error ? `Erro: ${scan.last_error}` : "Varredura finalizada!");
      }
    } catch (e) {
      console.error(e);
    }
  }, 1500);
}

async function triggerScan() {
  const mode = document.getElementById("scanModeSelect").value;
  const customHours = parseFloat(document.getElementById("customHoursInput").value) || null;
  const pages = parseInt(document.getElementById("pagesPerQuerySelect").value, 10) || 2;
  const isOfficial = document.getElementById("isOfficialCheckbox").checked;
  const sources = state.activeSource === "all" ? null : [state.activeSource];
  const src = getActiveSourceObj();

  try {
    const res = await fetchJSON("/api/scan", {
      method: "POST",
      body: JSON.stringify({
        mode,
        custom_hours: mode === "custom" ? customHours : null,
        is_official: isOfficial,
        sources,
        pages_per_query: pages,
        fetch_details: true,
      }),
    });
    updateScanUI(res.scan);
    showToast(`Varredura iniciada em ${src.name}!`);
  } catch (err) {
    showToast(err.message);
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
  document.getElementById("sourceTabs").classList.toggle("hidden", isOpen);
  document.getElementById("actionsMenu").classList.toggle("hidden", isOpen);
  document.getElementById("exitThreadBtn").classList.toggle("hidden", !isOpen);
  document.getElementById("scanPanel").classList.toggle("hidden", isOpen);
  if (isOpen) {
    document.getElementById("inhireTenantsSection").classList.add("hidden");
    document.getElementById("runsSection").classList.add("hidden");
  } else {
    updateActiveSourceHeader();
  }
}

async function clearJobs() {
  const src = getActiveSourceObj();
  const label = src.id === "all" ? "todas as fontes" : src.name;
  if (!window.confirm(`Limpar todas as vagas coletadas de ${label}?`)) {
    return;
  }

  const btn = document.getElementById("clearJobsBtn");
  btn.disabled = true;
  try {
    const res = await fetchJSON(
      `/api/jobs?source=${encodeURIComponent(state.activeSource)}`,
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
      `/api/jobs/clear-approved?source=${encodeURIComponent(state.activeSource)}`,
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

function setActionsMenuOpen(isOpen) {
  const btn = document.getElementById("actionsMenuBtn");
  const dropdown = document.getElementById("actionsDropdown");
  if (!btn || !dropdown) return;
  dropdown.classList.toggle("hidden", !isOpen);
  btn.setAttribute("aria-expanded", isOpen ? "true" : "false");
}

function bindEvents() {
  const menuBtn = document.getElementById("actionsMenuBtn");
  const menuContainer = document.getElementById("actionsMenu");
  if (menuBtn && menuContainer) {
    menuBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const isOpen = menuBtn.getAttribute("aria-expanded") === "true";
      setActionsMenuOpen(!isOpen);
    });
    document.addEventListener("click", (e) => {
      if (!menuContainer.contains(e.target)) {
        setActionsMenuOpen(false);
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        setActionsMenuOpen(false);
      }
    });
    document.getElementById("exportCsvBtn").addEventListener("click", () => {
      setActionsMenuOpen(false);
    });
  }

  document.getElementById("sourceTabs").addEventListener("click", (e) => {
    const tab = e.target.closest("button[data-source]");
    if (tab) {
      selectSource(tab.dataset.source);
    }
  });

  document.getElementById("scanModeSelect").addEventListener("change", (e) => {
    document
      .getElementById("customHoursField")
      .classList.toggle("hidden", e.target.value !== "custom");
    loadWindowPreview();
  });
  document.getElementById("customHoursInput").addEventListener("change", loadWindowPreview);
  document.getElementById("clearJobsBtn").addEventListener("click", clearJobs);
  document.getElementById("runScanBtn").addEventListener("click", triggerScan);

  document.getElementById("toggleRunsBtn").addEventListener("click", () => {
    setActionsMenuOpen(false);
    document.getElementById("runsSection").classList.toggle("hidden");
  });
  document.getElementById("closeRunsBtn").addEventListener("click", () => {
    document.getElementById("runsSection").classList.add("hidden");
  });

  document.getElementById("openThreadBtn").addEventListener("click", async () => {
    setActionsMenuOpen(false);
    setThreadMode(true);
    await loadThreadPreview();
  });
  document.getElementById("exitThreadBtn").addEventListener("click", () => {
    setThreadMode(false);
  });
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

  let searchDebounce = null;
  document.getElementById("searchInput").addEventListener("input", () => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(loadJobs, 250);
  });

  for (const id of ["filterLevel", "filterMode", "filterStatus", "filterRun"]) {
    document.getElementById(id).addEventListener("change", loadJobs);
  }

  const jobsList = document.getElementById("jobsList");
  jobsList.addEventListener("click", handleCardClick);
  jobsList.addEventListener("input", (e) => {
    if (e.target.matches("textarea.tweet-textarea")) {
      updateTextareaCounter(Number(e.target.dataset.id), e.target.value);
    }
  });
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

async function init() {
  initFallingPetals();
  bindEvents();
  await loadSources();
  await Promise.all([loadWindowPreview(), loadStats(), loadRuns(), loadJobs()]);
}

init();
