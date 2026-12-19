const KEYS = {
  authToken: "da_auth_token_v4",
  prefs: "da_prefs_v4",
  coupons: "da_coupons_v1",
  eliminated: "da_eliminated_v1",
  lastAnalysis: "da_last_analysis_v4",
};

const DEFAULT_PREFS = {
  safetyMargin: 0,
  defaultMode: "live",
};

function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function writeJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

export function loadAuthToken() {
  return localStorage.getItem(KEYS.authToken) || "";
}

export function saveAuthToken(token) {
  if (token) localStorage.setItem(KEYS.authToken, token);
  else localStorage.removeItem(KEYS.authToken);
}

export function loadPrefs() {
  return { ...DEFAULT_PREFS, ...readJson(KEYS.prefs, {}) };
}

export function savePrefs(prefs) {
  return writeJson(KEYS.prefs, prefs);
}

export function loadGuestCoupons() {
  const data = readJson(KEYS.coupons, []);
  return Array.isArray(data) ? data : [];
}

export function saveGuestCoupons(coupons) {
  return writeJson(KEYS.coupons, coupons);
}

export function loadGuestEliminated() {
  const data = readJson(KEYS.eliminated, []);
  return Array.isArray(data) ? data : [];
}

export function saveGuestEliminated(items) {
  return writeJson(KEYS.eliminated, items);
}

export function loadLastAnalysis() {
  return readJson(KEYS.lastAnalysis, null);
}

export function saveLastAnalysis(analysis) {
  return writeJson(KEYS.lastAnalysis, analysis);
}

export function exportBackupJson(coupons, eliminated) {
  const payload = {
    app: "deger-odakli-mac-analiz",
    version: 4,
    exported_at: new Date().toISOString(),
    prefs: loadPrefs(),
    coupons: coupons || loadGuestCoupons(),
    eliminated: eliminated || loadGuestEliminated(),
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const today = new Date().toISOString().slice(0, 10);
  a.href = url;
  a.download = `deger-analiz-yedek-${today}.json`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export async function importBackupJson(file) {
  const text = await file.text();
  const parsed = JSON.parse(text);
  if (!parsed || typeof parsed !== "object") {
    throw new Error("Geçersiz yedek dosyası formatı.");
  }
  if (parsed.prefs && typeof parsed.prefs === "object") {
    savePrefs({ ...DEFAULT_PREFS, ...parsed.prefs });
  }
  if (Array.isArray(parsed.coupons)) {
    saveGuestCoupons(parsed.coupons);
  }
  if (Array.isArray(parsed.eliminated)) {
    saveGuestEliminated(parsed.eliminated);
  }
  return {
    coupons: Array.isArray(parsed.coupons) ? parsed.coupons : [],
    eliminated: Array.isArray(parsed.eliminated) ? parsed.eliminated : [],
  };
}
