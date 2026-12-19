export function computeAltSinir(probability) {
  const p = Number(probability);
  if (!p || p <= 0) return 0;
  return Number((100 / p).toFixed(2));
}

export function computeEffectiveThreshold(probability, safetyMargin = 0) {
  const alt = computeAltSinir(probability);
  const margin = Number(safetyMargin) || 0;
  return Number((alt * (1 + margin / 100)).toFixed(2));
}

export function evaluateMatchValue(match, safetyMargin = 0) {
  const prob = Number(match.probability) || 0;
  const odd = Number(match.current_odd) || 0;
  const altSinir = computeAltSinir(prob);
  const effectiveThreshold = computeEffectiveThreshold(prob, safetyMargin);
  const edgePct = prob > 0 && odd > 0 ? Number((((prob / 100) * odd - 1) * 100).toFixed(1)) : 0;
  const decision = odd >= effectiveThreshold && odd > 1.0 ? "Değerli" : "Oynanmaz";

  match.alt_sinir = altSinir;
  match.effective_threshold = effectiveThreshold;
  match.edge_pct = edgePct;
  match.decision = decision;
  return match;
}

function packCoupon(level, title, subtitle, picked, emptyReason) {
  if (!picked.length) {
    return {
      level,
      title,
      subtitle,
      status: "Kupon çıkmaz",
      reason: emptyReason,
      total_odd: 0,
      win_probability: 0,
      matches: [],
    };
  }

  let totalOdd = 1;
  let winProb = 1;
  const items = picked.map((m) => {
    totalOdd *= Number(m.current_odd);
    winProb *= Number(m.probability) / 100;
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

  return {
    level,
    title,
    subtitle,
    status: "Hazır",
    reason: "",
    total_odd: Number(totalOdd.toFixed(2)),
    win_probability: Number((winProb * 100).toFixed(1)),
    matches: items,
  };
}

export function buildThreeTierCoupons(matches, safetyMargin = 0) {
  const evaluated = (matches || []).map((m) => evaluateMatchValue(m, safetyMargin));
  const valuable = evaluated.filter((m) => m.decision === "Değerli");

  const lowPool = valuable
    .filter((m) => Number(m.probability) >= 50)
    .sort((a, b) => Number(b.probability) - Number(a.probability) || Number(b.edge_pct) - Number(a.edge_pct));
  const lowPick = lowPool.length >= 2 ? lowPool.slice(0, 3) : [];
  const lowIds = new Set(lowPick.map((m) => m.id));

  const midPool = [...valuable].sort((a, b) => {
    const aScore = Number(a.probability) >= 44 && Number(a.probability) <= 74 ? 1 : 0;
    const bScore = Number(b.probability) >= 44 && Number(b.probability) <= 74 ? 1 : 0;
    return bScore - aScore || Number(b.edge_pct) - Number(a.edge_pct);
  });
  const midPick = midPool.length >= 3 ? midPool.slice(0, 4) : [];

  const highPool = valuable
    .filter((m) => Number(m.current_odd) >= 1.75 || Number(m.edge_pct) >= 3.5)
    .sort((a, b) => {
      const aUniq = lowIds.has(a.id) ? 0 : 1;
      const bUniq = lowIds.has(b.id) ? 0 : 1;
      return bUniq - aUniq || Number(b.edge_pct) - Number(a.edge_pct) || Number(b.current_odd) - Number(a.current_odd);
    });
  const highPick = highPool.length >= 2 ? highPool.slice(0, 3) : [];

  return [
    packCoupon(
      "low",
      "Düşük Riskli",
      "En yüksek olasılıklı 2–3 değerli maç",
      lowPick,
      `Güvenlik payı %${safetyMargin} sonrası en az 2 yüksek olasılıklı değerli maç bulunamadı.`
    ),
    packCoupon(
      "mid",
      "Orta Riskli",
      "Dengeli olasılık ve değer odaklı 3–4 maç",
      midPick,
      `Güvenlik payı %${safetyMargin} sonrası en az 3 dengeli değerli maç bulunamadı.`
    ),
    packCoupon(
      "high",
      "Yüksek Riskli",
      "Sürpriz / yüksek değer odaklı 2–3 maç",
      highPick,
      `Güvenlik payı %${safetyMargin} sonrası en az 2 yüksek oranlı değerli maç bulunamadı.`
    ),
  ];
}

export function deriveCouponOverallStatus(coupon) {
  const list = coupon.matches || [];
  if (!list.length) return "Beklemede";
  if (list.some((m) => m.status === "Yattı")) return "Yattı";
  if (list.every((m) => m.status === "Tuttu")) return "Tuttu";
  if (list.some((m) => m.status === "Canlı")) return "Canlı";
  return "Beklemede";
}
