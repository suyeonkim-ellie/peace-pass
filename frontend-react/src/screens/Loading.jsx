import { useState, useEffect } from "react";

const MESSAGES = [
  "조건에 맞는 DMZ 명소를 찾고 있어요",
  "최적의 이동 동선을 계산하고 있어요",
  "AI가 추천 이유를 작성하고 있어요",
  "방문 팁을 정리하고 있어요",
];

export default function Loading() {
  const [idx, setIdx] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => {
      setIdx((prev) => (prev + 1) % MESSAGES.length);
    }, 2200);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="loading-screen">
      <div className="loading-emoji">✦</div>
      <div className="spinner" />
      <h2 className="loading-title">AI가 코스를 만들고 있어요</h2>
      <p className="loading-msg">{MESSAGES[idx]}</p>
      <div className="loading-dots">
        {MESSAGES.map((_, i) => (
          <span key={i} className={`dot${i === idx ? " active" : ""}`} />
        ))}
      </div>
    </div>
  );
}
