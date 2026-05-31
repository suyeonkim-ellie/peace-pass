const BASE_URL = import.meta.env.VITE_API_URL || "https://dmz-453977595295.asia-northeast3.run.app";

export async function fetchRecommendation({ region, companion, style, duration }) {
  const params = new URLSearchParams({ region, companion, style, duration });
  const res = await fetch(`${BASE_URL}/api/recommend?${params}`);
  if (!res.ok) throw new Error(`서버 오류: ${res.status}`);
  return res.json();
}
