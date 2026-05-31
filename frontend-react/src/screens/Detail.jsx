import { useState } from "react";

const TABS = ["상세 정보", "체크리스트"];

function AccessRow({ label, value }) {
  const ok = ["가능", "있음", "YES"].includes(value);
  return (
    <div>
      <dt>{label}</dt>
      <dd className={ok ? "status-ok" : "status-warn"}>
        {value === "YES" ? "있음" : value === "UNKNOWN" ? "정보 확인 필요" : value || "정보 확인 필요"}
      </dd>
    </div>
  );
}

export default function Detail({ place, onBack }) {
  const [tab, setTab] = useState("상세 정보");
  const [checks, setChecks] = useState(
    Object.fromEntries((place.checklist || []).map((item) => [item, false]))
  );

  function toggleCheck(item) {
    setChecks((prev) => ({ ...prev, [item]: !prev[item] }));
  }

  return (
    <section className="detail-screen screen" style={{ padding: 0 }}>
      <div
        className="detail-visual"
        style={place.imageUrl ? {
          backgroundImage: `url(${place.imageUrl})`,
          backgroundSize: "cover",
          backgroundPosition: "center",
        } : {}}
      >
        <div className="overlay-bar">
          <button className="icon-btn" onClick={onBack} aria-label="뒤로가기"
            style={{ color: "#fff", background: "rgba(0,0,0,0.35)" }}>‹</button>
          <div className="top-actions">
            <button className="icon-btn" aria-label="공유" style={{ color: "#fff", background: "rgba(0,0,0,0.35)" }}>↗</button>
            <button className="icon-btn" aria-label="저장" style={{ color: "#fff", background: "rgba(0,0,0,0.35)" }}>♡</button>
          </div>
        </div>
      </div>

      <div className="detail-body">
        <h1>
          {place.name}
          {place.isDMZ && <span className="dmz-badge" style={{ marginLeft: 8 }}>DMZ</span>}
        </h1>
        <div className="meta" style={{ marginBottom: 8 }}>
          {place.category} · {place.region} · 코스 {place.id}번
        </div>
        {place.roleInCourse && (
          <span style={{ display: "inline-block", fontSize: 12, fontWeight: 600, color: "var(--primary)", background: "var(--primary-light)", padding: "3px 10px", borderRadius: 20, marginBottom: 10 }}>
            {place.roleInCourse}
          </span>
        )}
        <p className="detail-reason">{place.reason}</p>
        {place.visitTip && (
          <div style={{ background: "#f0fdf4", border: "1px solid #bbf7d0", borderRadius: 12, padding: "12px 14px", marginBottom: 16, fontSize: 13, color: "#166534", lineHeight: 1.6 }}>
            <strong style={{ display: "block", marginBottom: 4 }}>💡 방문 팁</strong>
            {place.visitTip}
          </div>
        )}

        <nav className="tabs" aria-label="탭">
          {TABS.map((t) => (
            <button key={t} className={`tab${tab === t ? " active" : ""}`} onClick={() => setTab(t)}>
              {t}
            </button>
          ))}
        </nav>

        {tab === "상세 정보" && (
          <section className="card info-card">
            <h2>관광지 상세 정보</h2>
            <dl className="info-list">
              <div><dt>주소</dt><dd>{place.address || "정보 확인 필요"}</dd></div>
              <div><dt>운영 시간</dt><dd>{place.operatingHours || "정보 확인 필요"}</dd></div>
              <div><dt>휴무일</dt><dd>{place.closedDays || "정보 확인 필요"}</dd></div>
              <div><dt>관람 포인트</dt><dd>{place.points || "-"}</dd></div>
            </dl>
          </section>
        )}

        {tab === "체크리스트" && (
          <section className="card info-card">
            <h2>방문 체크리스트</h2>
            <div className="check-list">
              {(place.checklist || []).map((item) => (
                <label key={item} className="check-item">
                  <input
                    type="checkbox"
                    checked={checks[item] || false}
                    onChange={() => toggleCheck(item)}
                  />
                  <span>{item}</span>
                </label>
              ))}
            </div>
          </section>
        )}

        <button className="primary-btn" onClick={onBack}>다른 코스 보기</button>
      </div>
    </section>
  );
}
