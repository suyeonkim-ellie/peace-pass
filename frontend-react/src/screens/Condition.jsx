const REGION_GROUPS = [
  {
    province: "경기도",
    regions: ["파주", "연천", "김포", "고양"],
  },
  {
    province: "강원도",
    regions: ["철원", "화천", "양구", "인제", "고성"],
  },
];

const COMPANION_OPTIONS = [
  { value: "혼자", icon: "🧍" },
  { value: "가족", icon: "👨‍👩‍👧" },
  { value: "친구", icon: "👫" },
  { value: "연인", icon: "💑" },
  { value: "시니어", icon: "👴" },
  { value: "아이 동반", icon: "🧒" },
];

const STYLE_OPTIONS = [
  { value: "역사·평화", icon: "🏛" },
  { value: "자연·생태", icon: "🌿" },
  { value: "조용한 여행", icon: "🤫" },
  { value: "체험형", icon: "🎯" },
  { value: "사진 명소", icon: "📷" },
];

const DURATION_OPTIONS = ["반나절", "당일", "1박 2일"];

export default function Condition({ cond, onChange, onBack, onGenerate, loading }) {
  function toggleMulti(key, value) {
    const arr = cond[key];
    onChange(key, arr.includes(value) ? arr.filter((v) => v !== value) : [...arr, value]);
  }

  const canGenerate = !loading && cond.region && cond.companions.length > 0 && cond.styles.length > 0;

  return (
    <div className="cond-screen">
      {/* 헤더 */}
      <header className="cond-header">
        <button className="icon-btn cond-back" onClick={onBack}>‹</button>
        <div>
          <div className="cond-title">DMZ 여행 코스 추천</div>
          <div className="cond-subtitle">AI가 맞춤 코스를 추천해드려요</div>
        </div>
      </header>

      <div className="cond-body">
        {/* 1. 지역 */}
        <section className="cond-section">
          <div className="cond-section-head">
            <span className="cond-num">1</span>
            <span className="cond-label">DMZ 중 어디로 가고 싶으신가요?</span>
            <span className="cond-badge">1개 선택</span>
          </div>
          {REGION_GROUPS.map(({ province, regions }) => (
            <div key={province} className="cond-province-group">
              <div className="cond-province-label">
                <span className="cond-province-bar" />
                {province}
              </div>
              <div className="cond-chips">
                {regions.map((r) => (
                  <button
                    key={r}
                    className={`cond-chip${cond.region === r ? " selected" : ""}`}
                    onClick={() => onChange("region", r)}
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </section>

        {/* 2. 동행자 */}
        <section className="cond-section">
          <div className="cond-section-head">
            <span className="cond-num">2</span>
            <span className="cond-label">누구랑 여행을 가나요?</span>
            <span className="cond-badge multi">중복 선택 가능</span>
          </div>
          <div className="cond-chips">
            {COMPANION_OPTIONS.map(({ value, icon }) => (
              <button
                key={value}
                className={`cond-chip icon-chip${cond.companions.includes(value) ? " selected" : ""}`}
                onClick={() => toggleMulti("companions", value)}
              >
                <span className="chip-icon">{icon}</span>
                {value}
              </button>
            ))}
          </div>
        </section>

        {/* 3. 스타일 */}
        <section className="cond-section">
          <div className="cond-section-head">
            <span className="cond-num">3</span>
            <span className="cond-label">선호하는 여행 스타일</span>
            <span className="cond-badge multi">중복 선택 가능</span>
          </div>
          <div className="cond-chips">
            {STYLE_OPTIONS.map(({ value, icon }) => (
              <button
                key={value}
                className={`cond-chip icon-chip${cond.styles.includes(value) ? " selected" : ""}`}
                onClick={() => toggleMulti("styles", value)}
              >
                <span className="chip-icon">{icon}</span>
                {value}
              </button>
            ))}
          </div>
        </section>

        {/* 4. 기간 */}
        <section className="cond-section">
          <div className="cond-section-head">
            <span className="cond-num">4</span>
            <span className="cond-label">여행 가능 시간</span>
            <span className="cond-badge">1개 선택</span>
          </div>
          <div className="cond-chips">
            {DURATION_OPTIONS.map((d) => (
              <button
                key={d}
                className={`cond-chip${cond.duration === d ? " selected" : ""}`}
                onClick={() => onChange("duration", d)}
              >
                {d}
              </button>
            ))}
          </div>
        </section>
      </div>

      {/* 하단 버튼 */}
      <div className="cond-footer">
        <button className="primary-btn" onClick={onGenerate} disabled={!canGenerate}>
          {loading
            ? <><span className="spinner" style={{ width: 20, height: 20, borderWidth: 2 }} /> 코스 생성 중...</>
            : <><span style={{ marginRight: 6 }}>✦</span>AI 코스 생성하기</>}
        </button>
      </div>
    </div>
  );
}
