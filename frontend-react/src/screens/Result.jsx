import CourseMap from "../components/CourseMap";

function PlaceCard({ place, onClick }) {
  return (
    <button className="place-card" onClick={() => onClick(place)}>
      <span className="small-badge">{place.id}</span>
      <span className="thumb">
        {place.imageUrl ? <img src={place.imageUrl} alt={place.name} /> : null}
      </span>
      <span className="place-info">
        <h3>
          {place.name}
          {place.isDMZ && <span className="dmz-badge">DMZ</span>}
        </h3>
        <span className="meta">{place.category} · {place.region}{place.roleInCourse ? ` · ${place.roleInCourse}` : ""}</span>
        <p>{place.reason}</p>
        <span className="detail-link">상세보기</span>
      </span>
      <span className="arrow">›</span>
    </button>
  );
}

export default function Result({ places, courseTitle, summary, cond, onBack, onReset, onSelectPlace, error }) {
  const regionText = cond.region || "파주";
  const durationText = cond.duration === "당일" ? "당일치기" : cond.duration;

  return (
    <section className="screen with-sticky">
      <header className="top-bar compact">
        <button className="icon-btn" onClick={onBack} aria-label="닫기">×</button>
        <span />
        <div className="top-actions">
          <button className="icon-btn" aria-label="공유">↗</button>
          <button className="icon-btn" aria-label="저장">♡</button>
        </div>
      </header>

      <section className="result-hero">
        <div className="round-visual" aria-hidden="true" />
        <h1 className="result-title">
          {courseTitle || `${regionText} DMZ, ${durationText}`}<br />
          <span className="blue">추천코스</span>입니다.
        </h1>
        <p className="lead">{summary || "Peace Path가 선택한 맞춤 동선으로 DMZ 여행을 준비해보세요."}</p>
      </section>

      {error && <div className="error-box">{error}</div>}

      <div style={{ borderRadius: 16, overflow: "hidden", marginBottom: 8 }}>
        <CourseMap places={places} />
      </div>
      <p className="hint">장소를 누르면 상세 정보, 체크리스트를 볼 수 있어요.</p>

      <section aria-label="추천 장소">
        {places.map((place) => (
          <PlaceCard key={place.id} place={place} onClick={onSelectPlace} />
        ))}
      </section>

      <div className="sticky-action">
        <button className="primary-btn" onClick={onReset}>다시 생성</button>
      </div>
    </section>
  );
}
