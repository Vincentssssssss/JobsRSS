(() => {
  "use strict";

  const MARKS_STORAGE_KEY = "jobsrss.static.marks.v1";
  const SORT_STORAGE_KEY = "jobsrss.sort";
  const DEFAULT_AI_LEVEL = "60";
  const DEFAULT_LIMIT = 500;
  const SAVED_MARK_FILTERS = new Set(["favorited", "applied"]);
  const UPDATE_DATE_SOURCES = new Set(["official_tencent", "official_huawei"]);

  const LOCATION_BADGES = {
    confirmed_shanghai: "Shanghai",
    confirmed_yangtze_delta: "Jiangsu/Zhejiang",
    confirmed_hong_kong: "Hong Kong",
    confirmed_malaysia: "Malaysia",
    confirmed_southeast_asia: "Southeast Asia",
    excluded: "Outside target areas",
  };

  const REGION_LABELS = {
    confirmed_shanghai: "Confirmed Shanghai",
    confirmed_yangtze_delta: "Confirmed Jiangsu/Zhejiang",
    confirmed_hong_kong: "Confirmed Hong Kong",
    confirmed_malaysia: "Confirmed Malaysia",
    confirmed_southeast_asia: "Confirmed Southeast Asia",
    unclassified: "Unclassified",
    excluded: "Outside target areas",
  };

  const AI_LABELS = {
    "80": "≥ 80",
    "70": "≥ 70",
    "60": "≥ 60",
    fit: "Any fit",
    off: "Off",
  };

  const MARK_LABELS = {
    "": "All",
    favorited: "★ Favorites",
    applied: "Applied",
    not_applied: "Not applied",
    not_viewed: "Not viewed",
  };

  const VERDICT_LABELS = {
    strong_fit: "Strong fit",
    possible_fit: "Possible fit",
    not_fit: "Not fit",
  };

  // Every project site on github.io shares one origin, so only the FX worker and
  // caches that used to live under this site's own path may be removed here.
  const LEGACY_CACHE_NAMES = new Set(["cny-fx-v1", "cny-fx-v2", "cny-fx-v3"]);

  function cleanupLegacyServiceWorkers() {
    const siteScope = new URL("./", window.location.href).href;
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.getRegistrations().then((regs) => {
        regs.forEach((reg) => {
          if (reg.scope === siteScope) {
            reg.unregister().catch(() => {});
          }
        });
      }).catch(() => {});
    }
    if ("caches" in window) {
      caches.keys().then((keys) => {
        keys.forEach((key) => {
          if (LEGACY_CACHE_NAMES.has(key)) {
            caches.delete(key).catch(() => {});
          }
        });
      }).catch(() => {});
    }
  }

  function loadMarks() {
    try {
      const raw = window.localStorage.getItem(MARKS_STORAGE_KEY);
      if (!raw) return {};
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch {
      return {};
    }
  }

  function saveMarks(marks) {
    try {
      window.localStorage.setItem(MARKS_STORAGE_KEY, JSON.stringify(marks));
    } catch {
      // Private browsing may refuse storage; marks stay in memory for the session.
    }
  }

  function loadSort() {
    try {
      const saved = window.localStorage.getItem(SORT_STORAGE_KEY);
      if (saved === "newest" || saved === "ai_score") return saved;
    } catch {
      // ignore
    }
    return "ai_score";
  }

  function saveSort(value) {
    try {
      window.localStorage.setItem(SORT_STORAGE_KEY, value);
    } catch {
      // ignore
    }
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeHref(url) {
    const raw = String(url || "").trim();
    if (!raw) return "";
    try {
      const parsed = new URL(raw);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch {
      return "";
    }
    return "";
  }

  function shortSource(source) {
    return String(source || "").replace(/^official_/, "");
  }

  function formatShortTime(value) {
    if (!value) return "";
    return new Date(value).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function formatShortDate(value) {
    if (!value) return "";
    return new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }

  function formatLongDate(value) {
    if (!value) return "";
    return new Date(value).toLocaleDateString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  }

  function formatAge(value) {
    if (!value) return "";
    const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const days = Math.round((startOfDay(new Date()) - startOfDay(new Date(value))) / 86_400_000);
    if (days <= 0) return "today";
    if (days < 30) return `${days}d ago`;
    const months = Math.floor(days / 30);
    return months < 12 ? `${months}mo ago` : `${Math.floor(days / 365)}y ago`;
  }

  function jobDate(job) {
    if (job.posted_at) {
      const kind = UPDATE_DATE_SOURCES.has(job.source) ? "Updated" : "Posted";
      const note =
        kind === "Updated" ? "This source only shows when the posting was last updated." : "";
      return { kind, value: job.posted_at, note };
    }
    if (job.first_seen_at) {
      return {
        kind: "First seen",
        value: job.first_seen_at,
        note: "This source gives no posting date; this is when JobsRSS first collected it.",
      };
    }
    return null;
  }

  function scoreTone(job) {
    if (job.llm_fit_score == null) return "pending";
    if (job.llm_verdict === "strong_fit") return "strong";
    return job.llm_verdict === "possible_fit" ? "possible" : "weak";
  }

  function regionBadge(job) {
    const label = LOCATION_BADGES[job.location_category];
    if (!label) return null;
    const place = job.location_label || job.location || "";
    return place.includes(label) ? null : label;
  }

  function placeParams(place) {
    const idx = place.indexOf(":");
    if (idx <= 0) return null;
    return [place.slice(0, idx), place.slice(idx + 1)];
  }

  function isTypingTarget(target) {
    if (!(target instanceof HTMLElement)) return false;
    return target.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName);
  }

  function splitLines(text) {
    if (!text) return [];
    return String(text)
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
  }

  const state = {
    meta: null,
    allJobs: [],
    filteredJobs: [],
    visibleJobs: [],
    descriptions: null,
    descriptionsLoading: false,
    marks: loadMarks(),
    query: "",
    place: "",
    sortBy: loadSort(),
    aiLevel: DEFAULT_AI_LEVEL,
    markFilter: "",
    source: "",
    locationCategory: "",
    minScore: 0,
    limit: DEFAULT_LIMIT,
    moreFiltersOpen: false,
    openJobId: null,
    lastOpenedJobId: null,
    filterRelaxed: false,
    aliasIndex: { cities: new Map(), countries: new Map() },
  };

  const dom = {
    versionTag: document.getElementById("versionTag"),
    snapshotMeta: document.getElementById("snapshotMeta"),
    exportCsvBtn: document.getElementById("exportCsvBtn"),
    statMatching: document.getElementById("statMatching"),
    statStrongFit: document.getElementById("statStrongFit"),
    statPossibleFit: document.getElementById("statPossibleFit"),
    statScored: document.getElementById("statScored"),
    searchInput: document.getElementById("searchInput"),
    locationSelect: document.getElementById("locationSelect"),
    sortSelect: document.getElementById("sortSelect"),
    aiChips: document.getElementById("aiChips"),
    markChips: document.getElementById("markChips"),
    moreToggleBtn: document.getElementById("moreToggleBtn"),
    moreBadge: document.getElementById("moreBadge"),
    moreArrow: document.getElementById("moreArrow"),
    moreFilters: document.getElementById("moreFilters"),
    sourceSelect: document.getElementById("sourceSelect"),
    regionSelect: document.getElementById("regionSelect"),
    ruleScoreSelect: document.getElementById("ruleScoreSelect"),
    limitSelect: document.getElementById("limitSelect"),
    filterSummary: document.getElementById("filterSummary"),
    sourceSummarySection: document.getElementById("sourceSummarySection"),
    sourceSummaryChips: document.getElementById("sourceSummaryChips"),
    coverageNotice: document.getElementById("coverageNotice"),
    workspace: document.getElementById("workspace"),
    jobList: document.getElementById("jobList"),
    detailBackdrop: document.getElementById("detailBackdrop"),
    detailPane: document.getElementById("detailPane"),
  };

  function getMark(jobId) {
    return state.marks[String(jobId)] || {};
  }

  function updateMark(jobId, patch) {
    const key = String(jobId);
    const current = { ...(state.marks[key] || {}) };
    Object.assign(current, patch);
    if (!current.favorited_at && !current.applied_at && !current.last_viewed_at) {
      delete state.marks[key];
    } else {
      state.marks[key] = current;
    }
    saveMarks(state.marks);
  }

  function recordView(jobId) {
    const current = getMark(jobId);
    updateMark(jobId, {
      last_viewed_at: new Date().toISOString(),
      view_count: (current.view_count || 0) + 1,
    });
  }

  function buildAliasIndex(catalog) {
    const cityMap = new Map();
    const countryMap = new Map();
    if (catalog && catalog.cities) {
      for (const [name, info] of Object.entries(catalog.cities)) {
        for (const alias of info.aliases || []) {
          cityMap.set(alias.toLowerCase(), name);
        }
      }
    }
    if (catalog && catalog.countries) {
      for (const [name, info] of Object.entries(catalog.countries)) {
        for (const alias of info.aliases || []) {
          countryMap.set(alias.toLowerCase(), name);
        }
      }
    }
    state.aliasIndex = { cities: cityMap, countries: countryMap };
  }

  function prepareJobs(rawJobs) {
    return rawJobs.map((job) => {
      const searchText = [
        job.title,
        job.company,
        job.location,
        job.location_label,
        job.source,
        shortSource(job.source),
        job.llm_role_family,
        job.llm_match_reasons,
      ]
        .filter(Boolean)
        .join("\n")
        .toLowerCase();

      const dateVal = job.posted_at || job.first_seen_at;
      const dateMs = dateVal ? Date.parse(dateVal) || 0 : 0;
      const citySet = new Set(job.cities || []);
      const countrySet = new Set(job.countries || []);
      if (job.country) countrySet.add(job.country);

      return {
        ...job,
        _searchText: searchText,
        _dateMs: dateMs,
        _citySet: citySet,
        _countrySet: countrySet,
      };
    });
  }

  function parseQueryTerms(raw) {
    return String(raw || "")
      .trim()
      .toLowerCase()
      .split(/\s+/)
      .filter(Boolean)
      .map((term) => ({
        text: term,
        city: state.aliasIndex.cities.get(term) || null,
        country: state.aliasIndex.countries.get(term) || null,
      }));
  }

  function matchesFilters(job, opts = {}) {
    const {
      ignorePlace = false,
      ignoreSource = false,
      ignoreLlm = false,
      terms = [],
    } = opts;

    const mark = getMark(job.id);
    const savedMarkView = SAVED_MARK_FILTERS.has(state.markFilter);

    if (state.markFilter === "favorited" && !mark.favorited_at) return false;
    if (state.markFilter === "applied" && !mark.applied_at) return false;
    if (state.markFilter === "not_applied" && mark.applied_at) return false;
    if (state.markFilter === "not_viewed" && mark.last_viewed_at) return false;

    const applyLlm = !ignoreLlm && !savedMarkView;
    if (applyLlm) {
      if (state.aiLevel !== "off") {
        if (job.llm_verdict !== "strong_fit" && job.llm_verdict !== "possible_fit") {
          return false;
        }
        if (state.aiLevel !== "fit") {
          const threshold = Number(state.aiLevel);
          if (job.llm_fit_score == null || job.llm_fit_score < threshold) {
            return false;
          }
        }
      } else if (state.minScore > 0 && (job.match_score || 0) < state.minScore) {
        return false;
      }
    }

    if (!ignoreSource && state.source && job.source !== state.source) {
      return false;
    }

    if (state.locationCategory && job.location_category !== state.locationCategory) {
      return false;
    }

    if (!ignorePlace && state.place) {
      const parsed = placeParams(state.place);
      if (parsed) {
        const [kind, name] = parsed;
        if (kind === "city" && !job._citySet.has(name)) return false;
        if (kind === "country" && !job._countrySet.has(name)) return false;
      }
    }

    for (const term of terms) {
      const textHit = job._searchText.includes(term.text);
      const cityHit = term.city ? job._citySet.has(term.city) : false;
      const countryHit = term.country ? job._countrySet.has(term.country) : false;
      if (!textHit && !cityHit && !countryHit) {
        return false;
      }
    }

    return !0;
  }

  function compareJobs(a, b) {
    if (state.sortBy === "ai_score") {
      const aScored = a.llm_fit_score != null;
      const bScored = b.llm_fit_score != null;
      if (aScored !== bScored) return aScored ? -1 : 1;
      if (aScored && bScored && b.llm_fit_score !== a.llm_fit_score) {
        return b.llm_fit_score - a.llm_fit_score;
      }
      if (!aScored && !bScored && b.match_score !== a.match_score) {
        return b.match_score - a.match_score;
      }
    }
    if (b._dateMs !== a._dateMs) return b._dateMs - a._dateMs;
    return b.id - a.id;
  }

  function computeLocations(jobs) {
    const catalog = state.meta?.location_catalog || { countries: {}, cities: {} };
    const countryCounts = new Map();
    const cityCounts = new Map();
    let unknown = 0;

    for (const job of jobs) {
      if (job._countrySet.size === 0) {
        unknown += 1;
      } else {
        for (const c of job._countrySet) {
          countryCounts.set(c, (countryCounts.get(c) || 0) + 1);
        }
      }
      for (const city of job._citySet) {
        cityCounts.set(city, (cityCounts.get(city) || 0) + 1);
      }
    }

    const byCountDesc = (a, b) => (b[1] !== a[1] ? b[1] - a[1] : a[0].localeCompare(b[0]));

    const countries = Array.from(countryCounts.entries())
      .sort(byCountDesc)
      .map(([country, count]) => {
        const label = catalog.countries[country]?.label || country;
        const cities = Array.from(cityCounts.entries())
          .filter(([city]) => catalog.cities[city]?.country === country)
          .sort(byCountDesc)
          .map(([city, cityCount]) => ({
            city,
            label: catalog.cities[city]?.label || city,
            count: cityCount,
          }));
        return { country, label, count, cities };
      });

    return { total: jobs.length, unknown, countries };
  }

  function placeLabel(value) {
    const parsed = placeParams(value);
    if (!parsed) return value;
    const catalog = state.meta?.location_catalog || { countries: {}, cities: {} };
    if (parsed[0] === "country") {
      return catalog.countries[parsed[1]]?.label || parsed[1];
    }
    if (parsed[0] === "city") {
      return catalog.cities[parsed[1]]?.label || parsed[1];
    }
    return parsed[1];
  }

  function renderLocationOptions(locData) {
    const current = state.place;
    const parts = [
      `<option value="">All locations (${locData.total})</option>`,
    ];

    const parsed = placeParams(current);
    const hasCurrent =
      !parsed ||
      locData.countries.some(
        (item) =>
          current === `country:${item.country}` ||
          item.cities.some((city) => current === `city:${city.city}`)
      );

    if (parsed && !hasCurrent) {
      parts.push(`<option value="${escapeHtml(current)}">${escapeHtml(placeLabel(current))} (0)</option>`);
    }

    for (const item of locData.countries) {
      parts.push(`<optgroup label="${escapeHtml(item.label)} (${item.count})">`);
      const isSingleCityState = item.cities.length === 1 && item.cities[0].city === item.country;
      if (!isSingleCityState) {
        parts.push(
          `<option value="${escapeHtml(`country:${item.country}`)}">All of ${escapeHtml(item.label)} (${item.count})</option>`
        );
      }
      for (const city of item.cities) {
        parts.push(
          `<option value="${escapeHtml(`city:${city.city}`)}">${escapeHtml(city.label)} (${city.count})</option>`
        );
      }
      parts.push("</optgroup>");
    }

    dom.locationSelect.innerHTML = parts.join("");
    dom.locationSelect.value = current;
    dom.locationSelect.title =
      locData.unknown > 0
        ? `${locData.unknown} jobs list no recognizable place and only appear under All locations.`
        : "";
  }

  function renderSourceOptions(sourceJobs) {
    const counts = new Map();
    for (const job of sourceJobs) {
      counts.set(job.source, (counts.get(job.source) || 0) + 1);
    }
    const allSources = Array.from(
      new Set([...(state.meta?.by_source || []).map((s) => s.source), ...counts.keys()])
    ).sort();

    const options = [`<option value="">All sources (${sourceJobs.length})</option>`];
    for (const src of allSources) {
      options.push(
        `<option value="${escapeHtml(src)}">${escapeHtml(shortSource(src))} (${counts.get(src) || 0})</option>`
      );
    }
    dom.sourceSelect.innerHTML = options.join("");
    dom.sourceSelect.value = state.source;
  }

  function renderSourceSummary() {
    const list = state.meta?.by_source || [];
    if (list.length === 0) {
      dom.sourceSummarySection.classList.add("hidden");
      return;
    }
    dom.sourceSummarySection.classList.remove("hidden");
    dom.sourceSummaryChips.innerHTML = list
      .map((item) => {
        const on = state.source === item.source ? " on" : "";
        return `<button type="button" class="chip${on}" data-source-chip="${escapeHtml(item.source)}">${escapeHtml(shortSource(item.source))}: ${item.count}</button>`;
      })
      .join("");
  }

  function renderChips() {
    const savedMarkView = SAVED_MARK_FILTERS.has(state.markFilter);

    dom.aiChips.querySelectorAll("button[data-ai]").forEach((btn) => {
      const val = btn.getAttribute("data-ai");
      const active = state.aiLevel === val;
      btn.classList.toggle("on", active);
      btn.setAttribute("aria-pressed", String(active));
      btn.disabled = savedMarkView;
    });

    let favCount = 0;
    let appCount = 0;
    for (const mark of Object.values(state.marks)) {
      if (mark.favorited_at) favCount += 1;
      if (mark.applied_at) appCount += 1;
    }

    dom.markChips.querySelectorAll("button[data-mark]").forEach((btn) => {
      const val = btn.getAttribute("data-mark") || "";
      const active = state.markFilter === val;
      btn.classList.toggle("on", active);
      btn.setAttribute("aria-pressed", String(active));
      const baseLabel = MARK_LABELS[val] || val;
      const count = val === "favorited" ? favCount : val === "applied" ? appCount : 0;
      btn.innerHTML = count
        ? `${escapeHtml(baseLabel)}<span class="filter-chip-count">${count}</span>`
        : escapeHtml(baseLabel);
    });

    dom.ruleScoreSelect.disabled = state.aiLevel !== "off";
    dom.ruleScoreSelect.title = state.aiLevel !== "off" ? "Applies when the AI filter is Off." : "";

    const ruleScoreActive = state.aiLevel === "off" && state.minScore > 0;
    const moreActive = [
      Boolean(state.source),
      Boolean(state.locationCategory),
      ruleScoreActive,
      state.limit !== DEFAULT_LIMIT,
    ].filter(Boolean).length;

    dom.moreBadge.textContent = String(moreActive);
    dom.moreBadge.classList.toggle("hidden", moreActive === 0);
    dom.moreToggleBtn.setAttribute("aria-expanded", String(state.moreFiltersOpen));
    dom.moreArrow.textContent = state.moreFiltersOpen ? "▴" : "▾";
    dom.moreFilters.classList.toggle("hidden", !state.moreFiltersOpen);
  }

  function renderFilterSummary(totalFiltered) {
    const savedMarkView = SAVED_MARK_FILTERS.has(state.markFilter);
    const activeFilters = [];
    if (state.query.trim()) {
      activeFilters.push({ key: "q", label: `“${state.query.trim()}”` });
    }
    if (state.place) {
      activeFilters.push({ key: "place", label: placeLabel(state.place) });
    }
    if (state.aiLevel !== DEFAULT_AI_LEVEL) {
      activeFilters.push({ key: "ai", label: `AI: ${AI_LABELS[state.aiLevel] || state.aiLevel}` });
    }
    if (state.markFilter) {
      activeFilters.push({ key: "mark", label: MARK_LABELS[state.markFilter] || state.markFilter });
    }
    if (state.source) {
      activeFilters.push({ key: "source", label: `Source: ${shortSource(state.source)}` });
    }
    if (state.locationCategory) {
      activeFilters.push({
        key: "region",
        label: REGION_LABELS[state.locationCategory] || state.locationCategory,
      });
    }
    if (state.aiLevel === "off" && state.minScore > 0) {
      activeFilters.push({ key: "rule", label: `Rule ≥ ${state.minScore}` });
    }
    if (state.limit !== DEFAULT_LIMIT) {
      activeFilters.push({
        key: "limit",
        label: state.limit === 0 ? "Show all" : `Show ${state.limit}`,
      });
    }

    const shownNote =
      state.visibleJobs.length < totalFiltered
        ? ` (showing ${state.visibleJobs.length})`
        : "";
    const parts = [
      `<strong>${totalFiltered} ${totalFiltered === 1 ? "job" : "jobs"}${shownNote}</strong>`,
    ];

    for (const item of activeFilters) {
      parts.push(
        `<button type="button" class="filter-tag" data-clear-key="${escapeHtml(item.key)}" title="Remove this filter">${escapeHtml(item.label)} <span>×</span></button>`
      );
    }

    if (activeFilters.length > 1) {
      parts.push(`<button type="button" class="filter-clear" data-clear-all="1">Clear all</button>`);
    }

    if (savedMarkView) {
      parts.push(
        `<span class="filter-summary-note">AI and rule score filters are ignored for Favorites and Applied.</span>`
      );
    }

    dom.filterSummary.innerHTML = parts.join("");
  }

  function renderMarkButtonsHtml(jobId, size = "tiny") {
    const mark = getMark(jobId);
    const favCls = mark.favorited_at ? " active-favorite" : "";
    const appCls = mark.applied_at ? " active-applied" : "";
    const favText = mark.favorited_at ? "★ Favorited" : "☆ Favorite";
    const appText = mark.applied_at ? "✓ Applied" : "Mark Applied";
    return `
      <button type="button" class="button ${size} mark-btn${favCls}" data-toggle-fav="${jobId}">${favText}</button>
      <button type="button" class="button ${size} mark-btn${appCls}" data-toggle-app="${jobId}">${appText}</button>
    `;
  }

  function renderMarkBadgesHtml(jobId) {
    const mark = getMark(jobId);
    if (!mark.applied_at && !mark.favorited_at && !mark.last_viewed_at) {
      return "";
    }
    const items = [];
    if (mark.applied_at) {
      items.push(`<span class="mark-badge applied">Applied ${escapeHtml(formatShortTime(mark.applied_at))}</span>`);
    }
    if (mark.favorited_at) {
      items.push(`<span class="mark-badge favorite">Favorited</span>`);
    }
    if (mark.last_viewed_at) {
      items.push(
        `<span class="mark-badge viewed">Viewed ${mark.view_count || 1}× · last ${escapeHtml(formatShortTime(mark.last_viewed_at))}</span>`
      );
    }
    return `<div class="mark-badges">${items.join("")}</div>`;
  }

  function renderJobList() {
    if (state.visibleJobs.length === 0) {
      let emptyHtml = "No jobs match these filters.";
      if (state.markFilter) {
        emptyHtml = "No jobs with this mark yet.";
      } else if (state.aiLevel !== "off") {
        emptyHtml = `No jobs match these filters. <button type="button" class="filter-clear" data-ai-off="1">Turn the AI filter off</button>`;
      } else {
        emptyHtml = `No jobs match these filters. <button type="button" class="filter-clear" data-clear-all="1">Clear all filters</button>`;
      }
      dom.jobList.innerHTML = `<div class="empty glass">${emptyHtml}</div>`;
      return;
    }

    const html = state.visibleJobs.map((job) => {
      const mark = getMark(job.id);
      const region = regionBadge(job);
      const date = jobDate(job);
      const href = safeHref(job.apply_url);
      const classes = [
        "job-card",
        "glass",
        mark.last_viewed_at ? "viewed" : "",
        mark.applied_at ? "applied" : "",
        job.id === state.openJobId ? "open" : "",
      ]
        .filter(Boolean)
        .join(" ");

      const scoreText =
        job.llm_fit_score != null
          ? `AI ${Math.round(job.llm_fit_score)}`
          : `Rule ${Math.round(job.match_score)}`;
      const scoreTitle = job.llm_verdict
        ? `${VERDICT_LABELS[job.llm_verdict] || job.llm_verdict}${job.llm_scorer ? ` · ${job.llm_scorer}` : ""}`
        : "AI score pending";

      const firstReason = splitLines(job.llm_match_reasons)[0] || "";
      const verdictBadge =
        job.llm_verdict && VERDICT_LABELS[job.llm_verdict]
          ? `<span class="verdict-badge ${escapeHtml(job.llm_verdict)}">${escapeHtml(VERDICT_LABELS[job.llm_verdict])}</span>`
          : "";

      return `
        <article id="job-${job.id}" class="${classes}">
          <div class="job-head" data-open-job="${job.id}">
            <div class="job-text">
              <h2>
                <button type="button" class="job-title" title="${escapeHtml(job.title)}">
                  ${mark.favorited_at ? '<span class="fav-star" title="Favorited">★ </span>' : ""}${escapeHtml(job.title)}
                </button>
              </h2>
              <p class="job-line" title="${escapeHtml(job.location)}">
                <span class="job-line-company">${escapeHtml(job.company)}</span>
                <span>${escapeHtml(job.location_label || job.location)}</span>
                <span>${escapeHtml(shortSource(job.source))}</span>
                ${job.llm_role_family ? `<span>${escapeHtml(job.llm_role_family)}</span>` : ""}
              </p>
              ${firstReason ? `<p class="job-snippet">${escapeHtml(firstReason)}</p>` : ""}
            </div>
            <div class="job-side">
              <span class="score ${scoreTone(job)}" title="${escapeHtml(scoreTitle)}">${escapeHtml(scoreText)}</span>
              ${
                date
                  ? `<span class="job-date${date.kind === "Posted" ? "" : " estimated"}" title="${escapeHtml(`${date.kind} ${formatLongDate(date.value)}${date.note ? `. ${date.note}` : ""}`)}">${escapeHtml(date.kind)} ${escapeHtml(formatShortDate(date.value))} · ${escapeHtml(formatAge(date.value))}</span>`
                  : ""
              }
            </div>
          </div>
          <div class="job-footer">
            ${verdictBadge}
            ${region ? `<span class="location-badge">${escapeHtml(region)}</span>` : ""}
            ${mark.applied_at ? `<span class="mark-badge applied">Applied ${escapeHtml(formatShortTime(mark.applied_at))}</span>` : ""}
            ${mark.last_viewed_at ? `<span class="mark-badge viewed">Viewed ${mark.view_count || 1}×</span>` : ""}
            <span class="job-footer-spacer"></span>
            ${
              href
                ? `<a class="button tiny primary" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer" data-apply-job="${job.id}">Apply Now</a>`
                : ""
            }
            <button type="button" class="button tiny" data-open-job="${job.id}">Details</button>
            ${renderMarkButtonsHtml(job.id, "tiny")}
          </div>
        </article>
      `;
    });

    dom.jobList.innerHTML = html.join("");
  }

  async function loadGzipJson(url) {
    const resp = await fetch(url, { cache: "no-cache" });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    if (typeof DecompressionStream === "undefined") {
      throw new Error("Browser cannot decompress gzip snapshots");
    }
    const stream = resp.body.pipeThrough(new DecompressionStream("gzip"));
    const text = await new Response(stream).text();
    return JSON.parse(text);
  }

  async function ensureDescriptionsLoaded() {
    if (state.descriptions || state.descriptionsLoading) return;
    state.descriptionsLoading = !0;
    try {
      state.descriptions = await loadGzipJson("./data/descriptions.json.gz");
    } catch {
      // keep null; detail pane falls back gracefully
    } finally {
      state.descriptionsLoading = false;
      if (state.openJobId != null) {
        renderDetailPane();
      }
    }
  }

  function renderDetailPane() {
    if (state.openJobId == null) {
      dom.workspace.classList.remove("split");
      dom.detailBackdrop.classList.add("hidden");
      dom.detailPane.classList.add("hidden");
      dom.detailPane.innerHTML = "";
      return;
    }

    const job = state.allJobs.find((item) => item.id === state.openJobId);
    if (!job) {
      closeJob();
      return;
    }

    dom.workspace.classList.add("split");
    dom.detailBackdrop.classList.remove("hidden");
    dom.detailPane.classList.remove("hidden");

    const date = jobDate(job);
    const applyHref = safeHref(job.apply_url);
    const sourceHref = safeHref(job.source_url);
    const scoreText =
      job.llm_fit_score != null
        ? `AI ${Math.round(job.llm_fit_score)}`
        : `Rule ${Math.round(job.match_score)}`;

    const matchReasons = splitLines(job.llm_match_reasons);
    const rejectReasons = splitLines(job.llm_reject_reasons);
    const missingSkills = splitLines(job.llm_missing_skills);

    const descEntry = state.descriptions ? state.descriptions[String(job.id)] : null;
    let descHtml = "";
    if (!state.descriptions && state.descriptionsLoading) {
      descHtml = `<p class="detail-loading">Loading full job description…</p>`;
    } else if (descEntry && Array.isArray(descEntry.sections) && descEntry.sections.length > 0) {
      descHtml = `<div class="description-sections">${descEntry.sections
        .map(
          (sec) => `
          <section class="description-section">
            <h4>${escapeHtml(sec.title)}</h4>
            <ul>${(sec.lines || []).map((line) => `<li>${escapeHtml(line)}</li>`).join("")}</ul>
          </section>`
        )
        .join("")}</div>`;
    } else if (descEntry && descEntry.description) {
      descHtml = `<p>${escapeHtml(descEntry.description)}</p>`;
    } else {
      descHtml = `<p class="detail-loading">No description available in this snapshot.</p>`;
    }

    dom.detailPane.innerHTML = `
      <div class="detail-header">
        <div>
          <p class="job-company">${escapeHtml(job.company)}</p>
          <h2>${escapeHtml(job.title)}</h2>
          <p class="job-meta">
            ${escapeHtml(job.location_label || job.location)} · ${escapeHtml(shortSource(job.source))}
            ${job.llm_role_family ? ` · ${escapeHtml(job.llm_role_family)}` : ""}
          </p>
          ${
            date
              ? `<p class="job-meta" title="${escapeHtml(date.note)}">${escapeHtml(date.kind)} ${escapeHtml(formatLongDate(date.value))} (${escapeHtml(formatAge(date.value))})${date.note ? `<span class="job-meta-note"> · ${escapeHtml(date.note)}</span>` : ""}</p>`
              : `<p class="job-meta">No posting date</p>`
          }
          ${
            job.location_label && job.location_label !== job.location
              ? `<p class="job-meta">Listed as: ${escapeHtml(job.location)}</p>`
              : ""
          }
          ${
            job.llm_verdict
              ? `<p class="job-meta">AI Verdict: <strong>${escapeHtml(VERDICT_LABELS[job.llm_verdict] || job.llm_verdict)}</strong>${job.llm_scorer ? ` (${escapeHtml(job.llm_scorer)})` : ""} · Rule score: ${Math.round(job.match_score)}</p>`
              : `<p class="job-meta">Rule score: ${Math.round(job.match_score)} · AI score pending</p>`
          }
          ${renderMarkBadgesHtml(job.id)}
        </div>
        <div class="detail-header-side">
          <span class="score ${scoreTone(job)}">${escapeHtml(scoreText)}</span>
          <button type="button" class="button small" data-close-detail="1" title="Close (Esc)">Close</button>
        </div>
      </div>

      <div class="detail-actions">
        ${
          applyHref
            ? `<a class="button small primary" href="${escapeHtml(applyHref)}" target="_blank" rel="noopener noreferrer" data-apply-job="${job.id}">Apply Now</a>`
            : ""
        }
        ${
          sourceHref && sourceHref !== applyHref
            ? `<a class="button small" href="${escapeHtml(sourceHref)}" target="_blank" rel="noopener noreferrer">Open Source</a>`
            : ""
        }
        ${renderMarkButtonsHtml(job.id, "small")}
      </div>

      <p class="detail-hint">J / K: next / previous job · Esc: close · Marks saved locally in your browser</p>

      ${
        matchReasons.length > 0
          ? `<div class="detail-description"><h3>AI Match Reasons</h3><ul class="reason-list">${matchReasons.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul></div>`
          : ""
      }
      ${
        rejectReasons.length > 0
          ? `<div class="detail-description"><h3>AI Reject / Caution Reasons</h3><ul class="reason-list">${rejectReasons.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul></div>`
          : ""
      }
      ${
        missingSkills.length > 0
          ? `<div class="detail-description"><h3>Missing Skills / Gaps</h3><ul class="reason-list">${missingSkills.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul></div>`
          : ""
      }

      <div class="detail-description">
        <h3>Description</h3>
        ${descHtml}
      </div>
    `;
  }

  function openJob(jobId) {
    state.openJobId = jobId;
    state.lastOpenedJobId = jobId;
    recordView(jobId);
    renderChips();
    renderJobList();
    renderDetailPane();
    void ensureDescriptionsLoaded();
    window.requestAnimationFrame(() => {
      document.getElementById(`job-${jobId}`)?.scrollIntoView({ block: "nearest" });
    });
  }

  function closeJob() {
    const prevId = state.lastOpenedJobId;
    state.openJobId = null;
    renderJobList();
    renderDetailPane();
    if (prevId != null) {
      window.requestAnimationFrame(() => {
        document.getElementById(`job-${prevId}`)?.scrollIntoView({ block: "center" });
      });
    }
  }

  function clearFilters() {
    state.query = "";
    state.place = "";
    state.aiLevel = DEFAULT_AI_LEVEL;
    state.markFilter = "";
    state.source = "";
    state.locationCategory = "";
    state.minScore = 0;
    state.limit = DEFAULT_LIMIT;
    dom.searchInput.value = "";
    dom.regionSelect.value = "";
    dom.ruleScoreSelect.value = "0";
    dom.limitSelect.value = String(DEFAULT_LIMIT);
    recomputeAndRender();
  }

  function recomputeAndRender() {
    const terms = parseQueryTerms(state.query);
    const counts = state.meta?.counts || {};
    const savedMarkView = SAVED_MARK_FILTERS.has(state.markFilter);

    let filtered = state.allJobs.filter((job) => matchesFilters(job, { terms }));
    const shouldRelax =
      !savedMarkView &&
      state.aiLevel !== "off" &&
      filtered.length === 0 &&
      (counts.llm_evaluated || 0) === 0 &&
      state.allJobs.length > 0;

    state.filterRelaxed = shouldRelax;
    if (shouldRelax) {
      filtered = state.allJobs.filter((job) => matchesFilters(job, { terms, ignoreLlm: !0 }));
    }

    filtered.sort(compareJobs);
    state.filteredJobs = filtered;
    state.visibleJobs = state.limit > 0 ? filtered.slice(0, state.limit) : filtered;

    const locScope = state.allJobs.filter((job) =>
      matchesFilters(job, { terms, ignorePlace: !0, ignoreLlm: shouldRelax })
    );
    const srcScope = state.allJobs.filter((job) =>
      matchesFilters(job, { terms, ignoreSource: !0, ignoreLlm: shouldRelax })
    );

    dom.statMatching.textContent = String(filtered.length);
    renderLocationOptions(computeLocations(locScope));
    renderSourceOptions(srcScope);
    renderSourceSummary();
    renderChips();
    renderFilterSummary(filtered.length);
    renderJobList();

    if (state.openJobId != null) {
      renderDetailPane();
    }
  }

  function renderMeta() {
    const meta = state.meta;
    if (!meta) return;
    const c = meta.counts || {};
    dom.versionTag.textContent = `v${meta.app_version || "2.2.4"}`;
    dom.statStrongFit.textContent = String(c.strong_fit ?? 0);
    dom.statPossibleFit.textContent = String(c.possible_fit ?? 0);
    dom.statScored.textContent = `${c.llm_evaluated ?? 0} / ${c.eligible_for_llm ?? 0}`;

    const updatedText = meta.generated_at ? formatShortTime(meta.generated_at) : "Unknown";
    const pctText = typeof c.eligible_coverage_pct === "number" ? `${c.eligible_coverage_pct}%` : "";
    const hpText =
      c.high_priority_total > 0
        ? ` · High-priority (rule ≥ 50): ${c.high_priority_covered}/${c.high_priority_total} (${c.high_priority_coverage_pct}%)`
        : "";
    dom.snapshotMeta.textContent =
      `Snapshot updated ${updatedText} · ${c.total_active ?? state.allJobs.length} active jobs · ` +
      `MiniMax AI scored ${c.llm_evaluated ?? 0} (${c.eligible_covered ?? 0}/${c.eligible_for_llm ?? 0} eligible, ${pctText})${hpText}`;

    if ((c.eligible_remaining ?? 0) > 0) {
      dom.coverageNotice.innerHTML =
        `AI coverage in this snapshot: <strong>${c.high_priority_covered ?? 0} / ${c.high_priority_total ?? 0}</strong> high-priority candidates (rule ≥ 50, ${c.high_priority_coverage_pct ?? 0}%) and ` +
        `<strong>${c.eligible_covered} / ${c.eligible_for_llm}</strong> total eligible jobs (${pctText}), ` +
        `with <strong>${c.strong_fit}</strong> strong fits and <strong>${c.possible_fit}</strong> possible fits rated by ${escapeHtml(meta.llm_scorer || "MiniMax")}. ` +
        `Switch AI to <strong>Off</strong> to browse all ${c.total_active} collected jobs by rule score.`;
      dom.coverageNotice.classList.remove("hidden");
    } else {
      dom.coverageNotice.classList.add("hidden");
    }
  }

  function exportFilteredCsv() {
    const headers = [
      "id",
      "company",
      "title",
      "location",
      "source",
      "llm_fit_score",
      "llm_verdict",
      "llm_role_family",
      "match_score",
      "posted_at",
      "apply_url",
      "llm_match_reasons",
    ];
    const csvCell = (val) => {
      const s = String(val ?? "").replace(/\r?\n/g, " | ");
      return `"${s.replace(/"/g, '""')}"`;
    };
    const rows = [headers.join(",")];
    for (const job of state.filteredJobs) {
      rows.push(
        [
          job.id,
          job.company,
          job.title,
          job.location_label || job.location,
          shortSource(job.source),
          job.llm_fit_score ?? "",
          job.llm_verdict ?? "",
          job.llm_role_family ?? "",
          job.match_score ?? "",
          job.posted_at || job.first_seen_at || "",
          safeHref(job.apply_url),
          job.llm_match_reasons ?? "",
        ]
          .map(csvCell)
          .join(",")
      );
    }
    const blob = new Blob(["\ufeff" + rows.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `jobsrss-filtered-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function bindEvents() {
    let searchTimer = null;
    dom.searchInput.addEventListener("input", () => {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => {
        state.query = dom.searchInput.value;
        recomputeAndRender();
      }, 180);
    });

    dom.locationSelect.addEventListener("change", () => {
      state.place = dom.locationSelect.value;
      recomputeAndRender();
    });

    dom.sortSelect.value = state.sortBy;
    dom.sortSelect.addEventListener("change", () => {
      state.sortBy = dom.sortSelect.value;
      saveSort(state.sortBy);
      recomputeAndRender();
    });

    dom.aiChips.addEventListener("click", (event) => {
      const btn = event.target.closest("button[data-ai]");
      if (!btn || btn.disabled) return;
      state.aiLevel = btn.getAttribute("data-ai") || DEFAULT_AI_LEVEL;
      recomputeAndRender();
    });

    dom.markChips.addEventListener("click", (event) => {
      const btn = event.target.closest("button[data-mark]");
      if (!btn) return;
      state.markFilter = btn.getAttribute("data-mark") || "";
      recomputeAndRender();
    });

    dom.moreToggleBtn.addEventListener("click", () => {
      state.moreFiltersOpen = !state.moreFiltersOpen;
      renderChips();
    });

    dom.sourceSelect.addEventListener("change", () => {
      state.source = dom.sourceSelect.value;
      recomputeAndRender();
    });

    dom.regionSelect.addEventListener("change", () => {
      state.locationCategory = dom.regionSelect.value;
      recomputeAndRender();
    });

    dom.ruleScoreSelect.addEventListener("change", () => {
      state.minScore = Number(dom.ruleScoreSelect.value || 0);
      recomputeAndRender();
    });

    dom.limitSelect.addEventListener("change", () => {
      state.limit = Number(dom.limitSelect.value || 0);
      recomputeAndRender();
    });

    dom.exportCsvBtn.addEventListener("click", exportFilteredCsv);

    dom.sourceSummaryChips.addEventListener("click", (event) => {
      const btn = event.target.closest("button[data-source-chip]");
      if (!btn) return;
      const src = btn.getAttribute("data-source-chip") || "";
      state.source = state.source === src ? "" : src;
      recomputeAndRender();
    });

    dom.filterSummary.addEventListener("click", (event) => {
      const clearAll = event.target.closest("[data-clear-all]");
      if (clearAll) {
        clearFilters();
        return;
      }
      const tag = event.target.closest("button[data-clear-key]");
      if (!tag) return;
      const key = tag.getAttribute("data-clear-key");
      if (key === "q") {
        state.query = "";
        dom.searchInput.value = "";
      } else if (key === "place") {
        state.place = "";
      } else if (key === "ai") {
        state.aiLevel = DEFAULT_AI_LEVEL;
      } else if (key === "mark") {
        state.markFilter = "";
      } else if (key === "source") {
        state.source = "";
      } else if (key === "region") {
        state.locationCategory = "";
        dom.regionSelect.value = "";
      } else if (key === "rule") {
        state.minScore = 0;
        dom.ruleScoreSelect.value = "0";
      } else if (key === "limit") {
        state.limit = DEFAULT_LIMIT;
        dom.limitSelect.value = String(DEFAULT_LIMIT);
      }
      recomputeAndRender();
    });

    function handleCardAction(event) {
      const favBtn = event.target.closest("button[data-toggle-fav]");
      if (favBtn) {
        const id = Number(favBtn.getAttribute("data-toggle-fav"));
        const mark = getMark(id);
        updateMark(id, { favorited_at: mark.favorited_at ? null : new Date().toISOString() });
        recomputeAndRender();
        return;
      }
      const appBtn = event.target.closest("button[data-toggle-app]");
      if (appBtn) {
        const id = Number(appBtn.getAttribute("data-toggle-app"));
        const mark = getMark(id);
        updateMark(id, { applied_at: mark.applied_at ? null : new Date().toISOString() });
        recomputeAndRender();
        return;
      }
      const applyLink = event.target.closest("a[data-apply-job]");
      if (applyLink) {
        const id = Number(applyLink.getAttribute("data-apply-job"));
        recordView(id);
        recomputeAndRender();
        return;
      }
      const closeBtn = event.target.closest("button[data-close-detail]");
      if (closeBtn) {
        closeJob();
        return;
      }
      const aiOffBtn = event.target.closest("button[data-ai-off]");
      if (aiOffBtn) {
        state.aiLevel = "off";
        recomputeAndRender();
        return;
      }
      const clearAllBtn = event.target.closest("button[data-clear-all]");
      if (clearAllBtn) {
        clearFilters();
        return;
      }
      const openTarget = event.target.closest("[data-open-job]");
      if (openTarget) {
        const id = Number(openTarget.getAttribute("data-open-job"));
        openJob(id);
      }
    }

    dom.jobList.addEventListener("click", handleCardAction);
    dom.detailPane.addEventListener("click", handleCardAction);
    dom.detailBackdrop.addEventListener("click", closeJob);

    window.addEventListener("keydown", (event) => {
      if (state.openJobId == null) return;
      if (event.metaKey || event.ctrlKey || event.altKey || isTypingTarget(event.target)) return;
      if (event.key === "Escape") {
        closeJob();
        return;
      }
      const step = event.key === "j" ? 1 : event.key === "k" ? -1 : 0;
      if (!step) return;
      const idx = state.visibleJobs.findIndex((j) => j.id === state.openJobId);
      const next = state.visibleJobs[idx + step];
      if (idx >= 0 && next) {
        event.preventDefault();
        openJob(next.id);
      }
    });
  }

  async function init() {
    cleanupLegacyServiceWorkers();
    bindEvents();
    try {
      const payload = await loadGzipJson("./data/jobs.json.gz");
      state.meta = payload.meta || {};
      buildAliasIndex(state.meta.location_catalog);
      state.allJobs = prepareJobs(payload.jobs || []);
      renderMeta();
      recomputeAndRender();
    } catch (err) {
      dom.snapshotMeta.textContent = "Failed to load job snapshot.";
      dom.jobList.innerHTML = `<div class="empty glass">Could not load <code>./data/jobs.json.gz</code> (${escapeHtml(err.message)}).</div>`;
    }
  }

  init();
})();
