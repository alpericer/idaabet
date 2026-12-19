import { buildThreeTierCoupons, evaluateMatchValue } from "./math_engine.js?v=7";
import {
  exportBackupJson,
  importBackupJson,
  loadAuthToken,
  loadGuestCoupons,
  loadGuestEliminated,
  loadLastAnalysis,
  loadPrefs,
  saveAuthToken,
  saveGuestCoupons,
  saveGuestEliminated,
  saveLastAnalysis,
  savePrefs,
} from "./storage.js?v=7";
import {
  couponSignature,
  esc,
  renderAnalysisSummary,
  renderCommunityView,
  renderComparisonTable,
  renderCouponsGrid,
  renderHeaderUser,
  renderProfileCardHtml,
  renderSimpleCouponCards,
  renderTrackingPanel,
  renderTransparencySummary,
} from "./ui.js?v=7";

const AVATAR_EMOJIS = ["⚽", "🔥", "🏆", "🦁", "🦅", "💛", "💙", "❤️", "🎯", "📈", "👑", "⚡"];
const AVATAR_COLORS = ["#f5c518", "#22c55e", "#38bdf8", "#ef4444", "#a855f7", "#f97316", "#ec4899", "#14b8a6"];

const state = {
  token: loadAuthToken(),
  user: null,
  prefs: loadPrefs(),
  coupons: loadGuestCoupons(),
  eliminated: loadGuestEliminated(),
  analysis: loadLastAnalysis(),
  selectedDay: "today",
  activeMode: loadPrefs().defaultMode || "live",
  expandedIds: new Set(),
  customSelectedIds: new Set(),
  savingLevels: new Set(),
  authMode: "login",
  dbInfo: null,
  editEmoji: "⚽",
  editColor: "#f5c518",
  editBanner: "gold",
};

const els = {
  headerUserBtn: document.getElementById("headerUserBtn"),
  banner: document.getElementById("globalBanner"),
  navTrackedCount: document.getElementById("navTrackedCount"),

  // Analyze
  dayBtns: document.querySelectorAll("[data-day]"),
  leagueSelect: document.getElementById("leagueSelect"),
  modeBtns: document.querySelectorAll("[data-mode]"),
  startBtn: document.getElementById("startBtn"),
  statusBtn: document.getElementById("statusBtn"),
  modeBadge: document.getElementById("modeBadge"),
  lastRunText: document.getElementById("lastRunText"),
  warningsBox: document.getElementById("warningsBox"),
  kpiTotal: document.getElementById("kpiTotal"),
  kpiValuable: document.getElementById("kpiValuable"),
  kpiIddaa: document.getElementById("kpiIddaa"),
  kpiSecondary: document.getElementById("kpiSecondary"),
  comparisonTable: document.getElementById("comparisonTable"),
  customCouponBar: document.getElementById("customCouponBar"),
  ccbCount: document.getElementById("ccbCount"),
  ccbOdd: document.getElementById("ccbOdd"),
  ccbProb: document.getElementById("ccbProb"),
  ccbTitleInput: document.getElementById("ccbTitleInput"),
  ccbClearBtn: document.getElementById("ccbClearBtn"),
  ccbSaveBtn: document.getElementById("ccbSaveBtn"),
  dbStatusBadge: document.getElementById("dbStatusBadge"),
  couponsGrid: document.getElementById("couponsGrid"),
  transparencyList: document.getElementById("transparencyList"),

  // Tracking
  statCouponRate: document.getElementById("statCouponRate"),
  statCouponSub: document.getElementById("statCouponSub"),
  statLegRate: document.getElementById("statLegRate"),
  statLegSub: document.getElementById("statLegSub"),
  statSavedRate: document.getElementById("statSavedRate"),
  statSavedSub: document.getElementById("statSavedSub"),
  savedCouponsList: document.getElementById("savedCouponsList"),
  eliminatedList: document.getElementById("eliminatedList"),
  statusCheckBtn2: document.getElementById("statusCheckBtn2"),

  // Community & Public Profile Modal
  refreshCommunityBtn: document.getElementById("refreshCommunityBtn"),
  communityProfiles: document.getElementById("communityProfiles"),
  communityCoupons: document.getElementById("communityCoupons"),
  publicProfileModal: document.getElementById("publicProfileModal"),
  publicProfileBody: document.getElementById("publicProfileBody"),
  closeModalBtn: document.getElementById("closeModalBtn"),

  // Profile / Auth
  authGuestCard: document.getElementById("authGuestCard"),
  authTabBtns: document.querySelectorAll("[data-auth-tab]"),
  authForm: document.getElementById("authForm"),
  authDisplayGroup: document.getElementById("authDisplayGroup"),
  authDisplayInput: document.getElementById("authDisplayInput"),
  authUsernameInput: document.getElementById("authUsernameInput"),
  authPasswordInput: document.getElementById("authPasswordInput"),
  authSubmitBtn: document.getElementById("authSubmitBtn"),

  profileLoggedArea: document.getElementById("profileLoggedArea"),
  myProfileCardHost: document.getElementById("myProfileCardHost"),
  editProfileForm: document.getElementById("editProfileForm"),
  editDisplayName: document.getElementById("editDisplayName"),
  editFavoriteTeam: document.getElementById("editFavoriteTeam"),
  editBio: document.getElementById("editBio"),
  editIsPublic: document.getElementById("editIsPublic"),
  emojiPicker: document.getElementById("emojiPicker"),
  colorPicker: document.getElementById("colorPicker"),
  bannerPicker: document.getElementById("bannerPicker"),
  mySharedCouponsList: document.getElementById("mySharedCouponsList"),
  logoutBtn: document.getElementById("logoutBtn"),

  // Preferences & Backup
  marginBtns: document.querySelectorAll("[data-margin]"),
  exportBtn: document.getElementById("exportBtn"),
  importInput: document.getElementById("importInput"),
  clearAllDataBtn: document.getElementById("clearAllDataBtn"),
};

function authHeaders() {
  const h = { "Content-Type": "application/json" };
  if (state.token) h["Authorization"] = `Bearer ${state.token}`;
  return h;
}

function notify(msg, type = "info", actionLabel = "", onAction = null) {
  els.banner.className = `banner ${type}`;
  els.banner.innerHTML = `<span>${esc(msg)}</span>${
    actionLabel ? `<button type="button" class="toast-action-btn" id="toastActionBtn">${esc(actionLabel)}</button>` : ""
  }`;
  if (actionLabel && onAction) {
    const ab = document.getElementById("toastActionBtn");
    if (ab) {
      ab.addEventListener("click", () => {
        els.banner.classList.add("hidden");
        onAction();
      });
    }
  }
  clearTimeout(notify._t);
  notify._t = setTimeout(() => els.banner.classList.add("hidden"), 5500);
}

function getSavedSignatures() {
  return new Set((state.coupons || []).map((c) => couponSignature(c)));
}

function buildCouponShareText(coupon) {
  const lines = [`📊 *${coupon.title}* — Değer Analiz`];
  (coupon.matches || []).forEach((m) => {
    lines.push(`• ${m.home_team} - ${m.away_team}: *${m.market}* (${Number(m.odd).toFixed(2)})`);
  });
  lines.push(`━━━━━━━━━━`);
  lines.push(`Toplam Oran: *${Number(coupon.total_odd).toFixed(2)}* | İhtimal: *%${Number(coupon.win_probability).toFixed(1)}*`);
  if (state.user) {
    lines.push(`Profil: ${window.location.origin}/#/u/${state.user.username}`);
  }
  return lines.join("\n");
}

async function shareCouponById(savedId) {
  const c = state.coupons.find((x) => x.saved_id === savedId);
  if (!c) return;
  const text = buildCouponShareText(c);
  if (navigator.share) {
    try {
      await navigator.share({ title: c.title, text });
      return;
    } catch {
      // user cancelled or fallback to clipboard
    }
  }
  try {
    await navigator.clipboard.writeText(text);
    notify("Kupon metni kopyalandı, WhatsApp'a yapıştırabilirsin!", "success");
  } catch {
    notify("Metin kopyalanamadı, lütfen tarayıcı izinlerini kontrol edin.", "error");
  }
}

function getCouponCallbacks() {
  return {
    onSaveCoupon: handleSaveCoupon,
    onOpenSaved: () => switchTab(state.user ? "profile" : "tracking"),
  };
}

function switchTab(tabName) {
  document.querySelectorAll("[data-tab-target]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tabTarget === tabName);
  });
  document.querySelectorAll(".screen").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `screen-${tabName}`);
  });
  if (tabName === "community") loadCommunity();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderPickers() {
  els.emojiPicker.innerHTML = AVATAR_EMOJIS.map(
    (em) => `<button type="button" class="emoji-opt ${em === state.editEmoji ? "active" : ""}" data-em="${em}">${em}</button>`
  ).join("");
  els.emojiPicker.querySelectorAll("[data-em]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.editEmoji = btn.dataset.em;
      renderPickers();
    });
  });

  els.colorPicker.innerHTML = AVATAR_COLORS.map(
    (col) => `<button type="button" class="color-opt ${col === state.editColor ? "active" : ""}" style="background:${col}" data-col="${col}" aria-label="${col}"></button>`
  ).join("");
  els.colorPicker.querySelectorAll("[data-col]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.editColor = btn.dataset.col;
      renderPickers();
    });
  });

  els.bannerPicker.querySelectorAll("[data-banner]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.banner === state.editBanner);
  });
}

function renderCustomCouponBar() {
  const matches = (state.analysis?.matches || []).filter((m) => state.customSelectedIds.has(m.id));
  if (!matches.length) {
    els.customCouponBar.classList.add("hidden");
    return;
  }
  let odd = 1;
  let prob = 1;
  matches.forEach((m) => {
    odd *= Number(m.current_odd) || 1;
    prob *= (Number(m.probability) || 50) / 100;
  });
  els.ccbCount.textContent = String(matches.length);
  els.ccbOdd.textContent = odd.toFixed(2);
  els.ccbProb.textContent = `%${(prob * 100).toFixed(1)}`;
  els.customCouponBar.classList.remove("hidden");
}

function renderDbBadge() {
  if (!els.dbStatusBadge) return;
  if (state.dbInfo?.persistent_cloud) {
    els.dbStatusBadge.textContent = "Bulut PostgreSQL Aktif ✓ (PC ↔ Telefon)";
    els.dbStatusBadge.className = "db-badge cloud";
  } else {
    els.dbStatusBadge.textContent = "Yerel SQLite (Bulut için DATABASE_URL ekle)";
    els.dbStatusBadge.className = "db-badge local";
  }
}

async function syncStateToServer() {
  if (!state.user || !state.token) return;
  try {
    await fetch("/api/my/state", {
      method: "PUT",
      headers: authHeaders(),
      body: JSON.stringify({
        safety_margin: Number(state.prefs.safetyMargin) || 0,
        last_analysis: state.analysis || null,
      }),
    });
  } catch {
    // non-fatal background sync
  }
}

function renderAll() {
  renderHeaderUser(els.headerUserBtn, state.user);
  renderDbBadge();
  els.navTrackedCount.textContent = String(state.coupons.length);

  els.modeBtns.forEach((b) => b.classList.toggle("active", b.dataset.mode === state.activeMode));
  els.dayBtns.forEach((b) => b.classList.toggle("active", b.dataset.day === state.selectedDay));
  els.marginBtns.forEach((b) => b.classList.toggle("active", Number(b.dataset.margin) === Number(state.prefs.safetyMargin)));

  renderAnalysisSummary(state.analysis, els);

  const matches = state.analysis?.matches || [];
  const coupons = state.analysis?.coupons || [];
  const cmpCallbacks = {
    onToggleDetail(id) {
      if (state.expandedIds.has(id)) state.expandedIds.delete(id);
      else state.expandedIds.add(id);
      renderComparisonTable(matches, state.prefs.safetyMargin, state.expandedIds, state.customSelectedIds, els.comparisonTable, cmpCallbacks);
    },
    onToggleCustomPick(id) {
      if (state.customSelectedIds.has(id)) state.customSelectedIds.delete(id);
      else state.customSelectedIds.add(id);
      renderComparisonTable(matches, state.prefs.safetyMargin, state.expandedIds, state.customSelectedIds, els.comparisonTable, cmpCallbacks);
      renderCustomCouponBar();
    },
    onManualOddChange(matchId, newOdd) {
      handleManualOddChange(matchId, newOdd);
    },
  };
  renderComparisonTable(matches, state.prefs.safetyMargin, state.expandedIds, state.customSelectedIds, els.comparisonTable, cmpCallbacks);
  renderCustomCouponBar();
  renderCouponsGrid(coupons, els.couponsGrid, Boolean(state.user), getSavedSignatures(), state.savingLevels, getCouponCallbacks());
  renderTransparencySummary(state.analysis?.transparency_summary || [], els.transparencyList);

  const trackCallbacks = {
    onShareCoupon: shareCouponById,
    async onDeleteCoupon(savedId) {
      if (state.user) {
        const res = await fetch(`/api/my/coupons/${encodeURIComponent(savedId)}`, {
          method: "DELETE",
          headers: authHeaders(),
        });
        if (res.ok) {
          const d = await res.json();
          if (d.user) state.user = d.user;
        }
      }
      state.coupons = state.coupons.filter((c) => c.saved_id !== savedId);
      if (!state.user) saveGuestCoupons(state.coupons);
      renderAll();
      notify("Kupon silindi.", "info");
    },
    async onTogglePublic(savedId, nextPub) {
      if (!state.user) return;
      const res = await fetch(`/api/my/coupons/${encodeURIComponent(savedId)}`, {
        method: "PATCH",
        headers: authHeaders(),
        body: JSON.stringify({ is_public: nextPub }),
      });
      if (res.ok) {
        const c = state.coupons.find((x) => x.saved_id === savedId);
        if (c) c.is_public = nextPub;
        renderAll();
        notify(nextPub ? "Kupon profilinde herkese açıldı." : "Kupon gizlendi.", "success");
      }
    },
    async onManualLegStatus(savedId, legIdx, newStatus) {
      const c = state.coupons.find((x) => x.saved_id === savedId);
      if (!c || !c.matches[legIdx]) return;
      c.matches[legIdx].status = newStatus;
      if (state.user) {
        const res = await fetch(`/api/my/coupons/${encodeURIComponent(savedId)}`, {
          method: "PATCH",
          headers: authHeaders(),
          body: JSON.stringify({ matches: c.matches }),
        });
        if (res.ok) {
          const d = await res.json();
          if (d.user) state.user = d.user;
        }
      } else {
        saveGuestCoupons(state.coupons);
      }
      renderAll();
    },
  };
  renderTrackingPanel(state.coupons, state.eliminated, Boolean(state.user), els, trackCallbacks);

  // Profile / Account Screen
  if (state.user) {
    els.authGuestCard.classList.add("hidden");
    els.profileLoggedArea.classList.remove("hidden");
    const copyBtn = `<button type="button" id="copyProfileLinkBtn" class="btn-secondary btn-sm">Linki Kopyala</button>`;
    els.myProfileCardHost.innerHTML = renderProfileCardHtml(state.user, copyBtn);
    const linkBtn = document.getElementById("copyProfileLinkBtn");
    if (linkBtn) {
      linkBtn.addEventListener("click", () => {
        const url = `${window.location.origin}/#/u/${state.user.username}`;
        navigator.clipboard?.writeText(url).then(
          () => notify(`Profil linki kopyalandı: ${url}`, "success"),
          () => notify(`Profil linkin: ${url}`, "info")
        );
      });
    }
    els.editDisplayName.value = state.user.display_name || "";
    els.editFavoriteTeam.value = state.user.favorite_team || "";
    els.editBio.value = state.user.bio || "";
    els.editIsPublic.checked = Boolean(state.user.is_public);
    state.editEmoji = state.user.avatar_emoji || "⚽";
    state.editColor = state.user.avatar_color || "#f5c518";
    state.editBanner = state.user.banner_theme || "gold";
    renderPickers();
    const myShared = state.coupons.filter((c) => c.is_public !== false);
    renderSimpleCouponCards(myShared, els.mySharedCouponsList, "Henüz profilinde paylaşılan kupon yok.", shareCouponById);
  } else {
    els.authGuestCard.classList.remove("hidden");
    els.profileLoggedArea.classList.add("hidden");
  }
}

function handleManualOddChange(matchId, newOdd) {
  if (!state.analysis?.matches) return;
  const target = state.analysis.matches.find((m) => m.id === matchId);
  if (!target) return;

  target.current_odd = Number(newOdd.toFixed(2));
  target.is_manual_odd = true;
  target.is_iddaa = true;
  target.odd_source = "Manuel İddaa Oranı";

  evaluateMatchValue(target, state.prefs.safetyMargin);
  state.analysis.coupons = buildThreeTierCoupons(state.analysis.matches, state.prefs.safetyMargin);
  saveLastAnalysis(state.analysis);

  const card = els.comparisonTable.querySelector(`[data-card-id="${CSS.escape(matchId)}"]`);
  if (card) {
    const isVal = target.decision === "Değerli";
    card.classList.toggle("is-val", isVal);
    card.classList.toggle("is-elim", !isVal);
    const badge = card.querySelector(".decision-badge");
    if (badge) {
      badge.textContent = target.decision;
      badge.className = `decision-badge ${isVal ? "val" : "elim"}`;
    }
    const edgeEl = card.querySelector(".cmp-sub strong");
    if (edgeEl) {
      edgeEl.textContent = target.edge_pct > 0 ? `+${target.edge_pct}%` : `${target.edge_pct}%`;
      edgeEl.className = target.edge_pct >= 0 ? "pos" : "neg";
    }
    const srcTag = card.querySelector(".src-tag");
    if (srcTag) {
      srcTag.textContent = "Manuel İddaa";
      srcTag.className = "src-tag manual";
    }
  }

  renderAnalysisSummary(state.analysis, els);
  renderCouponsGrid(state.analysis.coupons, els.couponsGrid, Boolean(state.user), getSavedSignatures(), state.savingLevels, getCouponCallbacks());
}

async function handleSaveCoupon(level) {
  if (state.savingLevels.has(level)) return;
  const c = (state.analysis?.coupons || []).find((x) => x.level === level);
  if (!c || c.status !== "Hazır") return;

  const sig = couponSignature(c);
  if (getSavedSignatures().has(sig)) {
    notify(
      `${c.title} zaten kayıtlı.`,
      "info",
      state.user ? "Profilde Gör" : "Takipte Gör",
      () => switchTab(state.user ? "profile" : "tracking")
    );
    return;
  }

  state.savingLevels.add(level);
  renderCouponsGrid(state.analysis.coupons, els.couponsGrid, Boolean(state.user), getSavedSignatures(), state.savingLevels, getCouponCallbacks());

  const saved = {
    ...JSON.parse(JSON.stringify(c)),
    saved_id: `cpn-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
    saved_at: new Date().toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }),
    is_demo: state.analysis.mode === "demo",
    is_public: true,
  };

  const elimMatches = (state.analysis.matches || [])
    .filter((m) => m.decision === "Oynanmaz")
    .map((em) => ({
      match_id: em.id,
      league_code: em.league_code,
      iso_date: em.iso_date,
      home_team: em.home_team,
      away_team: em.away_team,
      market: em.selection,
      odd: em.current_odd,
      alt_sinir: em.alt_sinir,
      is_demo: Boolean(em.is_demo),
      status: "Beklemede",
      score_text: "",
    }));

  try {
    if (state.user) {
      const res = await fetch("/api/my/coupons", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ coupon: saved, is_public: true }),
      });
      const d = await res.json();
      if (!res.ok) throw new Error(d.detail || "Kupon kaydedilemedi.");
      if (!d.already_saved && !state.coupons.some((x) => x.saved_id === d.coupon.saved_id)) {
        state.coupons.unshift(d.coupon);
      }
      if (d.user) state.user = d.user;

      if (elimMatches.length) {
        const er = await fetch("/api/my/eliminated", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ items: elimMatches }),
        });
        if (er.ok) state.eliminated = (await er.json()).items || state.eliminated;
      }
      renderAll();
      notify(
        d.already_saved ? `${c.title} zaten profilinde kayıtlı!` : `${c.title} kaydedildi ve profilinde paylaşıldı!`,
        "success",
        "Profilde Gör",
        () => switchTab("profile")
      );
      return;
    }

    state.coupons.unshift(saved);
    saveGuestCoupons(state.coupons);
    elimMatches.forEach((em) => {
      if (!state.eliminated.some((x) => x.match_id === em.match_id && x.market === em.market)) {
        state.eliminated.unshift(em);
      }
    });
    saveGuestEliminated(state.eliminated);
    renderAll();
    notify(
      `${c.title} cihazına kaydedildi.`,
      "success",
      "Takipte Gör",
      () => switchTab("tracking")
    );
  } catch (err) {
    notify(err.message, "error");
  } finally {
    state.savingLevels.delete(level);
    if (state.analysis?.coupons) {
      renderCouponsGrid(state.analysis.coupons, els.couponsGrid, Boolean(state.user), getSavedSignatures(), state.savingLevels, getCouponCallbacks());
    }
  }
}

async function runAnalyze() {
  els.startBtn.disabled = true;
  const orig = els.startBtn.textContent;
  els.startBtn.textContent = state.activeMode === "live" ? "Derin araştırma (İddaa + H2H + 48s Haber)..." : "Yükleniyor...";

  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        day: state.selectedDay,
        league: els.leagueSelect.value,
        mode: state.activeMode,
        safety_margin: Number(state.prefs.safetyMargin) || 0,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Analiz başarısız.");

    state.analysis = data;
    state.expandedIds.clear();
    state.customSelectedIds.clear();
    saveLastAnalysis(data);
    renderAll();
    syncStateToServer();
    notify(
      `${data.total_matches} maç analiz edildi (${data.iddaa_matched_count} İddaa Resmi • ${data.secondary_research_count} maçta 2. Kaynak çalıştı).`,
      "success"
    );
  } catch (err) {
    notify(`Hata: ${err.message}`, "error");
  } finally {
    els.startBtn.disabled = false;
    els.startBtn.textContent = orig;
  }
}

async function runStatusCheck() {
  const items = [];
  state.coupons.forEach((c) => {
    (c.matches || []).forEach((m) => {
      items.push({
        match_id: m.match_id,
        league_code: m.league_code || "",
        iso_date: m.iso_date || "",
        home_team: m.home_team,
        away_team: m.away_team,
        market: m.market,
        is_demo: Boolean(m.is_demo || c.is_demo),
      });
    });
  });
  state.eliminated.forEach((e) => {
    items.push({
      match_id: e.match_id,
      league_code: e.league_code || "",
      iso_date: e.iso_date || "",
      home_team: e.home_team,
      away_team: e.away_team,
      market: e.market,
      is_demo: Boolean(e.is_demo),
    });
  });

  if (!items.length) {
    notify("Kontrol edilecek kayıtlı kupon veya elenen maç yok.", "info");
    return;
  }

  els.statusBtn.disabled = true;
  els.statusBtn.textContent = "Kontrol...";
  try {
    const res = await fetch("/api/status", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ items }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Durum kontrolü başarısız.");

    const map = new Map();
    (data.results || []).forEach((r) => map.set(`${r.match_id}__${r.market}`, r));

    state.coupons.forEach((c) => {
      (c.matches || []).forEach((m) => {
        const hit = map.get(`${m.match_id}__${m.market}`);
        if (hit) {
          m.status = hit.status;
          m.score_text = hit.score_text;
        }
      });
    });
    state.eliminated.forEach((e) => {
      const hit = map.get(`${e.match_id}__${e.market}`);
      if (hit) {
        e.status = hit.status;
        e.score_text = hit.score_text;
      }
    });

    if (state.user) {
      await loadMeData();
    } else {
      saveGuestCoupons(state.coupons);
      saveGuestEliminated(state.eliminated);
    }
    renderAll();
    notify(`Skorlar güncellendi (${data.checked_at}).`, "success");
  } catch (err) {
    notify(`Durum hatası: ${err.message}`, "error");
  } finally {
    els.statusBtn.disabled = false;
    els.statusBtn.textContent = "Durum";
  }
}

async function loadMeData() {
  if (!state.token) {
    state.user = null;
    state.coupons = loadGuestCoupons();
    state.eliminated = loadGuestEliminated();
    return;
  }
  try {
    const res = await fetch("/api/auth/me", { headers: authHeaders() });
    if (!res.ok) {
      saveAuthToken("");
      state.token = "";
      state.user = null;
      state.coupons = loadGuestCoupons();
      state.eliminated = loadGuestEliminated();
      return;
    }
    const meData = await res.json();
    state.user = meData.user;
    const [cRes, eRes, sRes] = await Promise.all([
      fetch("/api/my/coupons", { headers: authHeaders() }),
      fetch("/api/my/eliminated", { headers: authHeaders() }),
      fetch("/api/my/state", { headers: authHeaders() }),
    ]);
    if (cRes.ok) state.coupons = (await cRes.json()).coupons || [];
    if (eRes.ok) state.eliminated = (await eRes.json()).items || [];
    if (sRes.ok) {
      const stData = await sRes.json();
      if (stData.safety_margin in { 0: 1, 5: 1, 10: 1 }) {
        state.prefs.safetyMargin = Number(stData.safety_margin);
        savePrefs(state.prefs);
      }
      if (stData.last_analysis) {
        state.analysis = stData.last_analysis;
        saveLastAnalysis(stData.last_analysis);
      }
    }
  } catch {
    // keep current state
  }
}

async function loadCommunity() {
  try {
    const [pRes, cRes] = await Promise.all([
      fetch("/api/community/profiles"),
      fetch("/api/community/coupons"),
    ]);
    const profiles = pRes.ok ? (await pRes.json()).profiles || [] : [];
    const coupons = cRes.ok ? (await cRes.json()).coupons || [] : [];
    renderCommunityView(profiles, coupons, els, openPublicProfile);
  } catch {
    notify("Topluluk verileri yüklenemedi.", "error");
  }
}

async function openPublicProfile(username) {
  try {
    const res = await fetch(`/api/users/${encodeURIComponent(username)}`);
    if (!res.ok) {
      notify("Bu profil bulunamadı veya gizli.", "error");
      return;
    }
    const data = await res.json();
    els.publicProfileBody.innerHTML = `
      ${renderProfileCardHtml(data.user)}
      <div class="modal-section-title">Paylaşılan Kuponlar</div>
      <div id="modalCouponsHost" class="saved-list"></div>
    `;
    renderSimpleCouponCards(
      data.coupons || [],
      document.getElementById("modalCouponsHost"),
      "Bu kullanıcı henüz kupon paylaşmadı."
    );
    els.publicProfileModal.classList.remove("hidden");
  } catch (err) {
    notify(`Profil hatası: ${err.message}`, "error");
  }
}

// ---------------------------------------------------------------------------
// Wire Events
// ---------------------------------------------------------------------------

document.querySelectorAll("[data-tab-target]").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tabTarget));
});

els.headerUserBtn.addEventListener("click", () => switchTab("profile"));

els.dayBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    state.selectedDay = btn.dataset.day;
    els.dayBtns.forEach((b) => b.classList.toggle("active", b === btn));
  });
});

els.modeBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    state.activeMode = btn.dataset.mode;
    state.prefs.defaultMode = state.activeMode;
    savePrefs(state.prefs);
    els.modeBtns.forEach((b) => b.classList.toggle("active", b === btn));
  });
});

els.startBtn.addEventListener("click", runAnalyze);
els.statusBtn.addEventListener("click", runStatusCheck);
els.statusCheckBtn2.addEventListener("click", runStatusCheck);
els.ccbClearBtn.addEventListener("click", () => {
  state.customSelectedIds.clear();
  renderAll();
});
els.ccbSaveBtn.addEventListener("click", async () => {
  const picked = (state.analysis?.matches || []).filter((m) => state.customSelectedIds.has(m.id));
  if (!picked.length) return;
  let totalOdd = 1;
  let winProb = 1;
  const items = picked.map((m) => {
    totalOdd *= Number(m.current_odd) || 1;
    winProb *= (Number(m.probability) || 50) / 100;
    return {
      match_id: m.id,
      league_code: m.league_code,
      league_short: m.league_short,
      date: m.date,
      iso_date: m.iso_date,
      time: m.time,
      home_team: m.home_team,
      away_team: m.away_team,
      market: m.selection,
      probability: m.probability,
      alt_sinir: m.alt_sinir,
      odd: Number(m.current_odd),
      odd_source: m.odd_source,
      is_demo: Boolean(m.is_demo),
      status: "Beklemede",
      score_text: "",
    };
  });
  const title = (els.ccbTitleInput.value || "").trim() || `Özel Kupon (${items.length} Maç)`;
  const customCoupon = {
    saved_id: `cpn-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
    title,
    level: "mid",
    total_odd: Number(totalOdd.toFixed(2)),
    win_probability: Number((winProb * 100).toFixed(1)),
    is_demo: Boolean(state.analysis?.mode === "demo"),
    is_public: true,
    saved_at: new Date().toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }),
    matches: items,
  };
  try {
    if (state.user) {
      const res = await fetch("/api/my/coupons", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ coupon: customCoupon, is_public: true }),
      });
      const d = await res.json();
      if (!res.ok) throw new Error(d.detail || "Kupon kaydedilemedi.");
      if (!d.already_saved) state.coupons.unshift(d.coupon);
      if (d.user) state.user = d.user;
    } else {
      state.coupons.unshift(customCoupon);
      saveGuestCoupons(state.coupons);
    }
    state.customSelectedIds.clear();
    els.ccbTitleInput.value = "";
    renderAll();
    notify(`"${title}" kaydedildi!`, "success", state.user ? "Profilde Gör" : "Takipte Gör", () =>
      switchTab(state.user ? "profile" : "tracking")
    );
  } catch (err) {
    notify(err.message, "error");
  }
});
els.refreshCommunityBtn.addEventListener("click", loadCommunity);
els.closeModalBtn.addEventListener("click", () => els.publicProfileModal.classList.add("hidden"));
els.publicProfileModal.addEventListener("click", (e) => {
  if (e.target === els.publicProfileModal) els.publicProfileModal.classList.add("hidden");
});

// Auth tabs & form
els.authTabBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    state.authMode = btn.dataset.authTab;
    els.authTabBtns.forEach((b) => b.classList.toggle("active", b === btn));
    els.authDisplayGroup.classList.toggle("hidden", state.authMode !== "register");
    els.authSubmitBtn.textContent = state.authMode === "register" ? "Üye Ol" : "Giriş Yap";
  });
});

els.authForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const isReg = state.authMode === "register";
  const endpoint = isReg ? "/api/auth/register" : "/api/auth/login";
  const payload = {
    username: els.authUsernameInput.value.trim(),
    password: els.authPasswordInput.value,
  };
  if (isReg) payload.display_name = els.authDisplayInput.value.trim();

  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || "İşlem başarısız.");
    state.token = d.token;
    saveAuthToken(d.token);
    els.authForm.reset();
    await loadMeData();
    renderAll();
    notify(isReg ? "Profilin oluşturuldu ve giriş yapıldı!" : "Hoş geldin!", "success");
  } catch (err) {
    notify(err.message, "error");
  }
});

els.bannerPicker.querySelectorAll("[data-banner]").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.editBanner = btn.dataset.banner;
    renderPickers();
  });
});

els.editProfileForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.user) return;
  try {
    const res = await fetch("/api/profile", {
      method: "PATCH",
      headers: authHeaders(),
      body: JSON.stringify({
        display_name: els.editDisplayName.value.trim(),
        favorite_team: els.editFavoriteTeam.value.trim(),
        bio: els.editBio.value.trim(),
        avatar_emoji: state.editEmoji,
        avatar_color: state.editColor,
        banner_theme: state.editBanner,
        is_public: els.editIsPublic.checked,
      }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || "Profil güncellenemedi.");
    state.user = d.user;
    renderAll();
    notify("Profilin başarıyla güncellendi!", "success");
  } catch (err) {
    notify(err.message, "error");
  }
});

els.logoutBtn.addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST", headers: authHeaders() }).catch(() => {});
  saveAuthToken("");
  state.token = "";
  state.user = null;
  state.coupons = loadGuestCoupons();
  state.eliminated = loadGuestEliminated();
  renderAll();
  notify("Çıkış yapıldı.", "info");
});

els.marginBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const val = Number(btn.dataset.margin) || 0;
    state.prefs.safetyMargin = val;
    savePrefs(state.prefs);
    if (state.analysis?.matches) {
      state.analysis.safety_margin = val;
      state.analysis.coupons = buildThreeTierCoupons(state.analysis.matches, val);
      saveLastAnalysis(state.analysis);
    }
    renderAll();
    syncStateToServer();
    notify(`Güvenlik payı %${val} olarak güncellendi.`, "info");
  });
});

els.exportBtn.addEventListener("click", () => {
  exportBackupJson(state.coupons, state.eliminated);
  notify("JSON yedek dosyası indirildi.", "success");
});

els.importInput.addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  try {
    const info = await importBackupJson(file);
    state.prefs = loadPrefs();
    if (!state.user) {
      state.coupons = info.coupons;
      state.eliminated = info.eliminated;
    }
    renderAll();
    notify(`Yedek geri yüklendi: ${info.coupons.length} kupon.`, "success");
  } catch (err) {
    notify(`Geri yükleme hatası: ${err.message}`, "error");
  } finally {
    e.target.value = "";
  }
});

els.clearAllDataBtn.addEventListener("click", () => {
  if (!confirm("Cihazdaki yerel misafir kupon geçmişi silinecek. Emin misin?")) return;
  saveGuestCoupons([]);
  saveGuestEliminated([]);
  if (!state.user) {
    state.coupons = [];
    state.eliminated = [];
  }
  renderAll();
  notify("Yerel geçmiş temizlendi.", "info");
});

// Hash route for sharing profiles: /#/u/username
function handleHashRoute() {
  const m = window.location.hash.match(/^#\/u\/([a-zA-Z0-9_]+)$/);
  if (m) openPublicProfile(m[1]);
}
window.addEventListener("hashchange", handleHashRoute);

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

// Boot
(async () => {
  try {
    const hr = await fetch("/api/health");
    if (hr.ok) state.dbInfo = (await hr.json()).db || null;
  } catch {
    // ignore
  }
  await loadMeData();
  renderAll();
  handleHashRoute();
  if (!state.analysis) {
    runAnalyze();
  }
})();
