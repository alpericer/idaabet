import { deriveCouponOverallStatus } from "./math_engine.js?v=8";

export function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function statusBadgeClass(status) {
  if (status === "Tuttu") return "st-won";
  if (status === "Yattı") return "st-lost";
  if (status === "Canlı") return "st-live";
  return "st-pending";
}

function formDots(arr) {
  if (!Array.isArray(arr) || !arr.length) return `<span class="muted">Bulamadım</span>`;
  return `<span class="form-pills">${arr
    .map((ch) => `<span class="form-dot form-${esc(ch)}">${esc(ch)}</span>`)
    .join("")}</span>`;
}

export function renderHeaderUser(el, user) {
  if (user) {
    el.innerHTML = `<span class="hdr-avatar" style="background:${esc(user.avatar_color)}">${esc(user.avatar_emoji)}</span><span>@${esc(user.username)}</span>`;
    el.className = "user-pill logged";
  } else {
    el.innerHTML = `<span>Giriş / Üye Ol</span>`;
    el.className = "user-pill";
  }
}

export function renderAnalysisSummary(analysis, els) {
  const matches = analysis?.matches || [];
  const valCount = matches.filter((m) => m.decision === "Değerli").length;
  const iddaaCount = matches.filter((m) => m.is_iddaa).length;
  const secCount = matches.filter((m) => Array.isArray(m.secondary_sources_used) && m.secondary_sources_used.length > 0).length;

  els.kpiTotal.textContent = String(matches.length);
  els.kpiValuable.textContent = String(valCount);
  els.kpiIddaa.textContent = String(iddaaCount);
  els.kpiSecondary.textContent = String(secCount);

  if (analysis) {
    els.modeBadge.textContent = analysis.mode_label || (analysis.mode === "demo" ? "Demo Modu" : "Canlı Akış");
    els.modeBadge.className = `mode-badge ${analysis.mode === "demo" ? "demo" : "live"}`;
    els.lastRunText.textContent = `Son analiz: ${analysis.analyzed_at} • Güvenlik payı: %${analysis.safety_margin}`;
  }

  const warnings = analysis?.warnings || [];
  if (warnings.length) {
    els.warningsBox.innerHTML = warnings.map((w) => `<div>⚠️ ${esc(w)}</div>`).join("");
    els.warningsBox.classList.remove("hidden");
  } else {
    els.warningsBox.classList.add("hidden");
  }
}

function renderOddsMoveHtml(mov) {
  if (!mov || !mov.opening_odd) {
    return `<span class="move-chip none">Açılış: Bulamadım</span>`;
  }
  const cur = mov.current_bookie_odd || mov.iddaa_odd;
  if (!cur) {
    return `<span class="move-chip none">Açılış: ${Number(mov.opening_odd).toFixed(2)}</span>`;
  }
  const pct = mov.change_pct;
  const cls = pct !== null && pct <= -3 ? "down" : pct !== null && pct >= 3 ? "up" : "flat";
  const arrow = pct !== null && pct <= -3 ? "↓" : pct !== null && pct >= 3 ? "↑" : "→";
  const pctTxt = pct !== null ? `${pct > 0 ? "+" : ""}${pct}%` : "";
  return `<span class="move-chip ${cls}">Açılış ${Number(mov.opening_odd).toFixed(2)} ${arrow} ${Number(cur).toFixed(2)} ${pctTxt}</span>`;
}

function renderPlayDistHtml(pd) {
  if (!pd) return "";
  const p1 = Number(pd["MS 1"] || 0);
  const px = Number(pd["MS X"] || 0);
  const p2 = Number(pd["MS 2"] || 0);
  const sharpHtml = pd.sharp_side
    ? `<span class="sharp-tag">Para girişi: ${esc(pd.sharp_side)} (${pd.sharp_drop_pct}%)</span>`
    : "";
  return `
    <div class="play-dist">
      <div class="play-bar">
        <div class="pb-1" style="width:${p1}%"></div>
        <div class="pb-x" style="width:${px}%"></div>
        <div class="pb-2" style="width:${p2}%"></div>
      </div>
      <div class="play-labels">
        <span>Oynanma Dağılımı: 1 %${p1} • X %${px} • 2 %${p2}</span>
        ${sharpHtml}
      </div>
    </div>
  `;
}

export function renderComparisonTable(matches, safetyMargin, expandedIds, customSelectedIds, container, callbacks) {
  if (!matches || !matches.length) {
    container.innerHTML = `<div class="empty-state">Güncel maçları, açılış oranlarını ve oynanma dağılımını çekmek için <strong>"Başla"</strong> butonuna dokunun.</div>`;
    return;
  }

  const rowsHtml = matches
    .map((m) => {
      const isVal = m.decision === "Değerli";
      const isOpen = expandedIds.has(m.id);
      const isCustomSel = customSelectedIds && customSelectedIds.has(m.id);
      const edgeTxt = m.edge_pct > 0 ? `+${m.edge_pct}%` : `${m.edge_pct}%`;

      let sourceBadge = `<span class="src-tag not-iddaa">${esc(m.odd_source || "İddaa değil")}</span>`;
      if (m.is_manual_odd) {
        sourceBadge = `<span class="src-tag manual">Manuel İddaa</span>`;
      } else if (m.is_iddaa) {
        sourceBadge = `<span class="src-tag iddaa">İddaa Resmi</span>`;
      }

      const secBadge =
        Array.isArray(m.secondary_sources_used) && m.secondary_sources_used.length
          ? `<span class="sec-src-badge">2. Öncelikli Kaynak</span>`
          : "";

      const ni = m.news_impact || {};
      const injParts = [];
      if (ni.home_neg_count > 0) injParts.push(`Ev ${ni.home_neg_count}`);
      if (ni.away_neg_count > 0) injParts.push(`Dep ${ni.away_neg_count}`);
      const injuryBadge = injParts.length
        ? `<span class="injury-pill">⚠ Eksik: ${injParts.join(" / ")}</span>`
        : "";
      const hPct = ni.home_lambda_mult ? Math.round((ni.home_lambda_mult - 1) * 100) : 0;
      const aPct = ni.away_lambda_mult ? Math.round((ni.away_lambda_mult - 1) * 100) : 0;
      const impactNote =
        hPct !== 0 || aPct !== 0
          ? ` (xG etkisi: Ev ${hPct > 0 ? "+" : ""}${hPct}%, Dep ${aPct > 0 ? "+" : ""}${aPct}%)`
          : "";

      const newsHtml =
        Array.isArray(m.news_48h) && m.news_48h.length
          ? m.news_48h
              .map(
                (n) => `
              <div class="news-item">
                <div class="news-title">${esc(n.title)}</div>
                <div class="news-meta">
                  ${n.priority_source ? `<span class="sec-inline">${esc(n.priority_source)}</span> • ` : ""}
                  ${esc(n.source)} • ${esc(n.date)}
                </div>
              </div>`
              )
              .join("")
          : `<div class="muted">Son 48 saate ait haber/kadro bilgisi: <strong>Bulamadım</strong></div>`;

      const secListHtml =
        Array.isArray(m.secondary_sources_used) && m.secondary_sources_used.length
          ? m.secondary_sources_used.map((s) => `<span class="sec-src-badge">${esc(s)}</span>`).join(" ")
          : `<span class="muted">Ek kaynak gerekmedi veya sonuç bulunamadı.</span>`;

      const mov = m.odds_movement || {};
      const miniMarkets = Object.entries(m.all_markets || {})
        .slice(0, 12)
        .map(
          ([mkt, info]) => `
          <div class="mini-mkt ${mkt === m.selection ? "selected" : ""}">
            <span>${esc(mkt)} ${info.is_iddaa ? "✓" : ""}</span>
            <strong>${Number(info.odd).toFixed(2)} <small>(%${info.prob})</small></strong>
          </div>`
        )
        .join("");

      const l5 = m.last5_stats || {};
      const renderL5Team = (label, st) => {
        if (!st) return `<div class="muted">${label}: <strong>Bulamadım</strong></div>`;
        return `<div><strong>${label}</strong>: Ort ${st.gf_avg} AG / ${st.ga_avg} YG • 2.5 Üst %${st.over25_pct} • KG %${st.btts_pct}<div class="muted">${(st.matches || []).map(esc).join(" | ")}</div></div>`;
      };
      const l5Html = l5.home || l5.away
        ? `<div class="l5-box">${renderL5Team("Ev", l5.home)}${renderL5Team("Dep", l5.away)}</div>`
        : `<div class="muted">Son 5 maç gol istatistiği: <strong>Bulamadım</strong></div>`;

      const h2h = m.h2h;
      const h2hHtml = h2h && Array.isArray(h2h.matches) && h2h.matches.length
        ? `<div class="h2h-box">
             <div><strong>${esc(h2h.summary)}</strong> • Ort ${h2h.avg_goals} gol • 2.5 Üst %${h2h.over25_pct} • KG %${h2h.btts_pct}</div>
             ${h2h.matches.map((hm) => `<div class="h2h-row"><span>${esc(hm.date)} • ${esc(hm.home)} - ${esc(hm.away)}</span><strong>${esc(hm.score)}</strong></div>`).join("")}
           </div>`
        : `<div class="muted">Kafa kafaya (H2H) geçmiş maç: <strong>Bulamadım</strong></div>`;

      return `
        <article class="cmp-card ${isVal ? "is-val" : "is-elim"}" data-card-id="${esc(m.id)}">
          <div class="cmp-main">
            <div class="cmp-match" data-toggle-detail="${esc(m.id)}">
              <div class="cmp-meta">
                <span class="league-tag">${esc(m.league_short)}</span>
                <span>${esc(m.time)}</span>
                ${sourceBadge}
                ${secBadge}
                ${injuryBadge}
              </div>
              <div class="cmp-teams">${esc(m.home_team)} — ${esc(m.away_team)}</div>
              <div class="cmp-sub">
                <span class="pick-chip">${esc(m.selection)}</span>
                ${renderOddsMoveHtml(mov)}
                <span class="muted">EV: <strong class="${m.edge_pct >= 0 ? "pos" : "neg"}">${edgeTxt}</strong></span>
                <button type="button" class="custom-pick-btn ${isCustomSel ? "selected" : ""}" data-custom-pick="${esc(m.id)}">${isCustomSel ? "✓ Seçili" : "+ Kupona Seç"}</button>
                <button type="button" class="detail-toggle-btn" data-toggle-detail="${esc(m.id)}">${isOpen ? "Gizle ▲" : "Detay ▼"}</button>
              </div>
              ${renderPlayDistHtml(m.play_distribution)}
            </div>

            <div class="cmp-nums">
              <div class="num-cell">
                <span>Olasılık</span>
                <strong>%${m.probability}</strong>
              </div>
              <div class="num-cell">
                <span>Alt Sınır${safetyMargin > 0 ? ` (+%${safetyMargin})` : ""}</span>
                <strong>${Number(m.alt_sinir).toFixed(2)}${safetyMargin > 0 ? `<small> / ${Number(m.effective_threshold).toFixed(2)}</small>` : ""}</strong>
              </div>
              <div class="num-cell odd-input-cell">
                <label for="odd-${esc(m.id)}">Güncel Oran</label>
                <input
                  id="odd-${esc(m.id)}"
                  class="manual-odd-input"
                  type="number"
                  step="0.01"
                  min="1.01"
                  max="100"
                  value="${Number(m.current_odd).toFixed(2)}"
                  data-odd-input="${esc(m.id)}"
                />
              </div>
              <div class="num-cell decision-cell">
                <span class="decision-badge ${isVal ? "val" : "elim"}">${esc(m.decision)}</span>
              </div>
            </div>
          </div>

          <div class="cmp-detail ${isOpen ? "open" : ""}">
            <div class="detail-grid">
              <div>
                <div class="detail-label">Büro &amp; Açılış Oranı Özeti</div>
                <div class="detail-text">Açılış (DraftKings): <strong>${mov.opening_odd ? Number(mov.opening_odd).toFixed(2) : "Bulamadım"}</strong></div>
                <div class="detail-text">Güncel (DraftKings): <strong>${mov.current_bookie_odd ? Number(mov.current_bookie_odd).toFixed(2) : "Bulamadım"}</strong></div>
                <div class="detail-text">İddaa Resmi: <strong>${mov.iddaa_odd ? Number(mov.iddaa_odd).toFixed(2) : "Bulamadım"}</strong></div>
              </div>
              <div>
                <div class="detail-label">Puan Durumu</div>
                <div class="detail-text">Ev: ${esc(m.home_standing_text)}</div>
                <div class="detail-text">Dep: ${esc(m.away_standing_text)}</div>
              </div>
              <div>
                <div class="detail-label">Son 5 Maç Formu</div>
                <div class="detail-text form-row"><span>Ev:</span> ${formDots(m.home_form)}</div>
                <div class="detail-text form-row"><span>Dep:</span> ${formDots(m.away_form)}</div>
              </div>
            </div>

            <div class="detail-block">
              <div class="detail-label">Son 5 Maç Gol, 2.5 Üst &amp; KG İstatistiği</div>
              ${l5Html}
            </div>

            <div class="detail-block">
              <div class="detail-label">Kafa Kafaya Geçmiş Maçlar (H2H)</div>
              ${h2hHtml}
            </div>

            <div class="detail-block">
              <div class="detail-label">2. Öncelikli Kaynak Araştırması</div>
              <div class="sec-pills-wrap">${secListHtml}</div>
            </div>

            <div class="detail-block">
              <div class="detail-label">Analiz Gerekçesi (${esc(m.analysis_source || "")})</div>
              <div class="detail-text">${esc(m.reasoning)}</div>
            </div>

            <div class="detail-block">
              <div class="detail-label">Sakat / Cezalı Analizi (Son 48 Saat)</div>
              <div class="detail-text">${esc(m.injuries_summary || "Bulamadım")}${esc(impactNote)}</div>
            </div>

            <div class="detail-block">
              <div class="detail-label">Son 48 Saat Haberler</div>
              ${newsHtml}
            </div>

            <div class="detail-block">
              <div class="detail-label">Tüm Market Oranları &amp; Olasılıkları (✓ = İddaa Resmi)</div>
              <div class="mini-mkts-grid">${miniMarkets}</div>
            </div>
          </div>
        </article>
      `;
    })
    .join("");

  container.innerHTML = rowsHtml;

  container.querySelectorAll("[data-toggle-detail]").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.target.closest(".manual-odd-input") || e.target.closest(".custom-pick-btn")) return;
      callbacks.onToggleDetail(el.dataset.toggleDetail);
    });
  });

  container.querySelectorAll("[data-custom-pick]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      callbacks.onToggleCustomPick(btn.dataset.customPick);
    });
  });

  container.querySelectorAll("[data-odd-input]").forEach((input) => {
    input.addEventListener("input", () => {
      const val = parseFloat(input.value);
      if (!Number.isFinite(val) || val <= 1.0) return;
      callbacks.onManualOddChange(input.dataset.oddInput, val);
    });
  });
}

export function couponSignature(coupon) {
  const title = String(coupon?.title || "").trim().toLowerCase();
  const legs = (coupon?.matches || [])
    .map((m) => `${String(m.match_id || "")}::${String(m.market || "")}`)
    .sort()
    .join("||");
  return `${title}|${legs}`;
}

export function renderCouponsGrid(coupons, container, isLoggedIn, savedSignatures, savingLevels, callbacks) {
  if (!coupons || !coupons.length) {
    container.innerHTML = "";
    return;
  }

  container.innerHTML = coupons
    .map((c) => {
      const isOk = c.status === "Hazır";
      const sig = isOk ? couponSignature(c) : "";
      const isSaved = isOk && savedSignatures && savedSignatures.has(sig);
      const isSaving = isOk && savingLevels && savingLevels.has(c.level);

      const listHtml = isOk
        ? c.matches
            .map(
              (m) => `
            <div class="cpn-match-row">
              <div>
                <div class="cpn-teams">${esc(m.home_team)} — ${esc(m.away_team)}</div>
                <div class="cpn-meta">${esc(m.league_short)} • ${esc(m.time)} • %${m.probability}</div>
              </div>
              <div class="cpn-right">
                <span class="pick-chip">${esc(m.market)}</span>
                <strong>${Number(m.odd).toFixed(2)}</strong>
              </div>
            </div>`
            )
            .join("")
        : `<div class="cpn-empty">
             <strong>Kupon çıkmaz</strong>
             <p>${esc(c.reason)}</p>
           </div>`;

      let actionBtnHtml = "";
      if (isOk) {
        if (isSaved) {
          actionBtnHtml = `<button type="button" class="btn-saved" data-goto-saved="${esc(c.level)}">✓ Kaydedildi — ${isLoggedIn ? "Profilde Gör" : "Takipte Gör"}</button>`;
        } else if (isSaving) {
          actionBtnHtml = `<button type="button" class="btn-primary btn-sm" disabled>Kaydediliyor...</button>`;
        } else {
          actionBtnHtml = `<button type="button" class="btn-primary btn-sm" data-save-coupon="${esc(c.level)}">${isLoggedIn ? "Kaydet & Paylaş" : "Kuponu Kaydet"}</button>`;
        }
      }

      return `
        <article class="coupon-tier-card tier-${esc(c.level)} ${isOk ? "" : "is-empty"}">
          <div class="cpn-head">
            <div>
              <h3>${esc(c.title)}</h3>
              <p>${esc(c.subtitle)}</p>
            </div>
            <span class="cpn-status-chip ${isOk ? "ok" : "none"}">${esc(c.status)}</span>
          </div>

          <div class="cpn-body">${listHtml}</div>

          ${
            isOk
              ? `<div class="cpn-foot">
                   <div class="cpn-totals">
                     <div><span>Toplam Oran</span><strong class="accent">${Number(c.total_odd).toFixed(2)}</strong></div>
                     <div><span>Tutma İhtimali</span><strong class="pos">%${Number(c.win_probability).toFixed(1)}</strong></div>
                   </div>
                   ${actionBtnHtml}
                 </div>`
              : ""
          }
        </article>
      `;
    })
    .join("");

  container.querySelectorAll("[data-save-coupon]").forEach((btn) => {
    btn.addEventListener("click", () => callbacks.onSaveCoupon(btn.dataset.saveCoupon));
  });
  container.querySelectorAll("[data-goto-saved]").forEach((btn) => {
    btn.addEventListener("click", () => callbacks.onOpenSaved());
  });
}

export function renderTransparencySummary(items, container) {
  if (!items || !items.length) {
    container.innerHTML = `<div class="muted">Tüm maçlarda birincil veriler eksiksiz.</div>`;
    return;
  }
  container.innerHTML = items
    .map((it) => {
      const secHtml = (it.secondary_sources || []).length
        ? `<div class="trans-sec">🔎 ${it.secondary_sources.map(esc).join(" • ")}</div>`
        : "";
      const gapsHtml = (it.gaps || []).length
        ? `<div class="trans-gap">⚠️ ${it.gaps.map(esc).join(" • ")}</div>`
        : "";
      return `
        <div class="trans-row">
          <strong>${esc(it.match)}</strong>
          ${secHtml}
          ${gapsHtml}
        </div>`;
    })
    .join("");
}

export function renderTrackingPanel(coupons, eliminated, isLoggedIn, els, callbacks) {
  const totalCoupons = coupons.length;
  let wonCoupons = 0;
  let lostCoupons = 0;
  let wonLegs = 0;
  let lostLegs = 0;

  coupons.forEach((c) => {
    const overall = deriveCouponOverallStatus(c);
    if (overall === "Tuttu") wonCoupons++;
    if (overall === "Yattı") lostCoupons++;
    (c.matches || []).forEach((m) => {
      if (m.status === "Tuttu") wonLegs++;
      if (m.status === "Yattı") lostLegs++;
    });
  });

  const settledCoupons = wonCoupons + lostCoupons;
  const couponRate = settledCoupons > 0 ? ((wonCoupons / settledCoupons) * 100).toFixed(1) : "0.0";
  const settledLegs = wonLegs + lostLegs;
  const legRate = settledLegs > 0 ? ((wonLegs / settledLegs) * 100).toFixed(1) : "0.0";

  const elimLost = eliminated.filter((e) => e.status === "Yattı").length;
  const elimWon = eliminated.filter((e) => e.status === "Tuttu").length;
  const elimSettled = elimLost + elimWon;
  const savedRate = elimSettled > 0 ? ((elimLost / elimSettled) * 100).toFixed(1) : "0.0";

  els.statCouponRate.textContent = `%${couponRate}`;
  els.statCouponSub.textContent = `${wonCoupons} Tuttu / ${lostCoupons} Yattı (${totalCoupons} toplam)`;
  els.statLegRate.textContent = `%${legRate}`;
  els.statLegSub.textContent = `${wonLegs} / ${settledLegs} maç`;
  els.statSavedRate.textContent = `%${savedRate}`;
  els.statSavedSub.textContent = `${elimLost} tuzak elendi / ${elimSettled} sonuçlandı`;

  if (!coupons.length) {
    els.savedCouponsList.innerHTML = `<div class="empty-state">Henüz kayıtlı kupon yok. Analiz ekranından kupon kaydederek takip edebilir ve profilinde paylaşabilirsin.</div>`;
  } else {
    els.savedCouponsList.innerHTML = coupons
      .map((c) => {
        const overall = deriveCouponOverallStatus(c);
        const legsHtml = (c.matches || [])
          .map(
            (m, i) => `
            <div class="tracked-leg">
              <div>
                <div class="cpn-teams">${esc(m.home_team)} — ${esc(m.away_team)}</div>
                <div class="cpn-meta">${esc(m.market)} @ ${Number(m.odd).toFixed(2)} ${m.score_text ? `• Skor: <strong>${esc(m.score_text)}</strong>` : ""}</div>
              </div>
              <div class="leg-actions">
                <span class="st-badge ${statusBadgeClass(m.status)}">${esc(m.status)}</span>
                <select class="mini-status-select" data-cpn-id="${esc(c.saved_id)}" data-leg-idx="${i}">
                  <option value="Beklemede" ${m.status === "Beklemede" ? "selected" : ""}>Beklemede</option>
                  <option value="Canlı" ${m.status === "Canlı" ? "selected" : ""}>Canlı</option>
                  <option value="Tuttu" ${m.status === "Tuttu" ? "selected" : ""}>Tuttu</option>
                  <option value="Yattı" ${m.status === "Yattı" ? "selected" : ""}>Yattı</option>
                </select>
              </div>
            </div>`
          )
          .join("");

        const shareToggle = isLoggedIn
          ? `<button type="button" class="share-toggle-btn ${c.is_public ? "pub" : ""}" data-toggle-pub="${esc(c.saved_id)}" data-cur-pub="${c.is_public ? "1" : "0"}">${c.is_public ? "Profilde Açık" : "Gizli"}</button>`
          : "";
        const shareBtn = `<button type="button" class="btn-share" data-share-cpn="${esc(c.saved_id)}">Paylaş</button>`;

        return `
          <article class="saved-coupon-card">
            <div class="cpn-head">
              <div>
                <h3>${esc(c.title)} ${c.is_demo ? `<span class="src-tag">Demo</span>` : ""}</h3>
                <p>${esc(c.saved_at)} • Oran: <strong>${Number(c.total_odd).toFixed(2)}</strong> • İhtimal: %${Number(c.win_probability).toFixed(1)}</p>
              </div>
              <div class="head-btns">
                ${shareBtn}
                ${shareToggle}
                <span class="st-badge ${statusBadgeClass(overall)}">${esc(overall)}</span>
                <button class="danger-btn" data-del-cpn="${esc(c.saved_id)}">Sil</button>
              </div>
            </div>
            <div class="tracked-legs">${legsHtml}</div>
          </article>
        `;
      })
      .join("");

    els.savedCouponsList.querySelectorAll("[data-del-cpn]").forEach((btn) => {
      btn.addEventListener("click", () => callbacks.onDeleteCoupon(btn.dataset.delCpn));
    });
    els.savedCouponsList.querySelectorAll("[data-share-cpn]").forEach((btn) => {
      btn.addEventListener("click", () => callbacks.onShareCoupon(btn.dataset.shareCpn));
    });
    els.savedCouponsList.querySelectorAll("[data-toggle-pub]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextPub = btn.dataset.curPub !== "1";
        callbacks.onTogglePublic(btn.dataset.togglePub, nextPub);
      });
    });
    els.savedCouponsList.querySelectorAll(".mini-status-select").forEach((sel) => {
      sel.addEventListener("change", () => {
        callbacks.onManualLegStatus(sel.dataset.cpnId, Number(sel.dataset.legIdx), sel.value);
      });
    });
  }

  if (!eliminated.length) {
    els.eliminatedList.innerHTML = `<div class="muted">Kupon kaydedildiğinde elenen ("Oynanmaz") maçlar burada izlenir.</div>`;
  } else {
    els.eliminatedList.innerHTML = eliminated
      .slice(0, 15)
      .map(
        (e) => `
        <div class="elim-row">
          <div>
            <strong>${esc(e.home_team)} — ${esc(e.away_team)}</strong>
            <div class="muted">${esc(e.market)} @ ${Number(e.odd).toFixed(2)} (Alt Sınır ${Number(e.alt_sinir).toFixed(2)}) ${e.score_text ? `• Skor: ${esc(e.score_text)}` : ""}</div>
          </div>
          <span class="st-badge ${statusBadgeClass(e.status)}">${esc(e.status)}</span>
        </div>`
      )
      .join("");
  }
}

export function renderProfileCardHtml(user, extraButtonHtml = "") {
  const st = user.stats || { coupon_count: 0, coupon_win_rate: 0, leg_hit_rate: 0 };
  return `
    <div class="profile-hero banner-${esc(user.banner_theme || "gold")}">
      <div class="profile-hero-top">
        <div class="profile-avatar" style="background:${esc(user.avatar_color || "#f5c518")}">${esc(user.avatar_emoji || "⚽")}</div>
        <div class="profile-identity">
          <h2>${esc(user.display_name)}</h2>
          <div class="profile-handle">@${esc(user.username)} ${user.favorite_team ? `• ${esc(user.favorite_team)}` : ""}</div>
          ${user.bio ? `<p class="profile-bio">${esc(user.bio)}</p>` : `<p class="profile-bio muted">Henüz biyografi eklenmedi.</p>`}
        </div>
        ${extraButtonHtml}
      </div>
      <div class="profile-stats-bar">
        <div><strong>${st.coupon_count}</strong><span>Paylaşılan Kupon</span></div>
        <div><strong class="accent">%${st.coupon_win_rate}</strong><span>Kupon Tutma</span></div>
        <div><strong class="pos">%${st.leg_hit_rate}</strong><span>Maç İsabet</span></div>
      </div>
    </div>
  `;
}

export function renderCommunityView(profiles, coupons, els, onOpenProfile) {
  if (!profiles.length) {
    els.communityProfiles.innerHTML = `<div class="muted">Henüz herkese açık profil yok. İlk profili <strong>Profil</strong> sekmesinden oluştur!</div>`;
  } else {
    els.communityProfiles.innerHTML = profiles
      .map(
        (u) => `
        <button type="button" class="member-card" data-open-user="${esc(u.username)}">
          <div class="member-avatar" style="background:${esc(u.avatar_color)}">${esc(u.avatar_emoji)}</div>
          <div class="member-info">
            <strong>${esc(u.display_name)}</strong>
            <span>@${esc(u.username)} ${u.favorite_team ? `• ${esc(u.favorite_team)}` : ""}</span>
          </div>
          <div class="member-stats">
            <strong class="accent">%${u.stats?.coupon_win_rate ?? 0}</strong>
            <span>${u.stats?.coupon_count ?? 0} kupon</span>
          </div>
        </button>`
      )
      .join("");
    els.communityProfiles.querySelectorAll("[data-open-user]").forEach((btn) => {
      btn.addEventListener("click", () => onOpenProfile(btn.dataset.openUser));
    });
  }

  if (!coupons.length) {
    els.communityCoupons.innerHTML = `<div class="empty-state">Henüz paylaşılan kupon yok. Giriş yapıp kupon kaydettiğinde burada ve profilinde görünür!</div>`;
  } else {
    els.communityCoupons.innerHTML = coupons
      .map((c) => {
        const a = c.author || {};
        const legs = (c.matches || [])
          .map(
            (m) => `
            <div class="cpn-match-row">
              <div>
                <div class="cpn-teams">${esc(m.home_team)} — ${esc(m.away_team)}</div>
                <div class="cpn-meta">${esc(m.market)} @ ${Number(m.odd).toFixed(2)} ${m.score_text ? `• ${esc(m.score_text)}` : ""}</div>
              </div>
              <span class="st-badge ${statusBadgeClass(m.status)}">${esc(m.status)}</span>
            </div>`
          )
          .join("");

        return `
          <article class="saved-coupon-card">
            <div class="cpn-head">
              <button type="button" class="author-btn" data-open-user="${esc(a.username)}">
                <span class="hdr-avatar" style="background:${esc(a.avatar_color || "#f5c518")}">${esc(a.avatar_emoji || "⚽")}</span>
                <div>
                  <strong>${esc(a.display_name || a.username)}</strong>
                  <div class="muted">@${esc(a.username)} • ${esc(c.saved_at)}</div>
                </div>
              </button>
              <span class="st-badge ${statusBadgeClass(c.overall_status)}">${esc(c.overall_status)}</span>
            </div>
            <div class="tracked-legs">
              <div class="comm-coupon-meta">
                <span>${esc(c.title)}</span>
                <span>Oran: <strong class="accent">${Number(c.total_odd).toFixed(2)}</strong> • İhtimal: <strong class="pos">%${Number(c.win_probability).toFixed(1)}</strong></span>
              </div>
              ${legs}
            </div>
          </article>
        `;
      })
      .join("");

    els.communityCoupons.querySelectorAll("[data-open-user]").forEach((btn) => {
      btn.addEventListener("click", () => onOpenProfile(btn.dataset.openUser));
    });
  }
}

export function renderSimpleCouponCards(coupons, container, emptyText, onShareCoupon = null) {
  if (!coupons.length) {
    container.innerHTML = `<div class="empty-state">${esc(emptyText)}</div>`;
    return;
  }
  container.innerHTML = coupons
    .map((c) => {
      const ov = c.overall_status || deriveCouponOverallStatus(c);
      const legs = (c.matches || [])
        .map(
          (m) => `
          <div class="cpn-match-row">
            <div>
              <div class="cpn-teams">${esc(m.home_team)} — ${esc(m.away_team)}</div>
              <div class="cpn-meta">${esc(m.market)} @ ${Number(m.odd).toFixed(2)} ${m.score_text ? `• ${esc(m.score_text)}` : ""}</div>
            </div>
            <span class="st-badge ${statusBadgeClass(m.status)}">${esc(m.status)}</span>
          </div>`
        )
        .join("");
      const shareHtml = onShareCoupon
        ? `<button type="button" class="btn-share" data-simple-share="${esc(c.saved_id)}">Paylaş</button>`
        : "";
      return `
        <article class="saved-coupon-card">
          <div class="cpn-head">
            <div>
              <h3>${esc(c.title)}</h3>
              <p>${esc(c.saved_at)} • Oran: <strong>${Number(c.total_odd).toFixed(2)}</strong> • İhtimal: %${Number(c.win_probability).toFixed(1)}</p>
            </div>
            <div class="head-btns">
              ${shareHtml}
              <span class="st-badge ${statusBadgeClass(ov)}">${esc(ov)}</span>
            </div>
          </div>
          <div class="tracked-legs">${legs}</div>
        </article>
      `;
    })
    .join("");

  if (onShareCoupon) {
    container.querySelectorAll("[data-simple-share]").forEach((btn) => {
      btn.addEventListener("click", () => onShareCoupon(btn.dataset.simpleShare));
    });
  }
}
