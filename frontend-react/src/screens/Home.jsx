export default function Home({ onStart }) {
  return (
    <section className="screen">
      <header className="top-bar">
        <span />
        <div className="brand">
          <strong>Peace Path</strong>
          <span>DMZ 여행 추천 서비스</span>
        </div>
        <button className="icon-btn" aria-label="저장">♡</button>
      </header>

      <div className="hero-card" role="img" aria-label="DMZ 평화의 길">
        <div className="hero-label">PEACE PATH</div>
        <div className="hero-dmz">DMZ</div>
      </div>

      <h1 className="headline">
        당신에게 맞는<br />
        <span className="blue">DMZ 여행 코스</span>를 찾아보세요
      </h1>
      <p className="lead">
        AI가 조건에 맞는 코스를 추천하고,<br />
        체크리스트까지 한 번에 보여드려요.
      </p>

      <section className="feature-grid" aria-label="주요 기능">
        {[
          { icon: "✦", title: "AI 추천", desc: "조건에 맞는 DMZ 코스를 추천해드려요" },
          { icon: "✓", title: "체크리스트", desc: "여행 준비부터 체크까지 한 번에" },
        ].map(({ icon, title, desc }) => (
          <article key={title} className="card feature-card">
            <span className="feature-icon">{icon}</span>
            <strong>{title}</strong>
            <p>{desc}</p>
          </article>
        ))}
      </section>

      <button className="primary-btn" onClick={onStart}>시작하기</button>
    </section>
  );
}
