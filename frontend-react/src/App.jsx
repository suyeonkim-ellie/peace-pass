import { useState, useEffect } from "react";
import Home from "./screens/Home";
import Condition from "./screens/Condition";
import Result from "./screens/Result";
import Detail from "./screens/Detail";
import Loading from "./screens/Loading";
import { fetchRecommendation } from "./api";

const INITIAL_COND = {
  region: "파주",
  companions: ["가족"],
  styles: ["역사·평화"],
  duration: "당일",
};

const SESSION_KEY = "peacepath_state_v2";

function loadSession() {
  try {
    const saved = sessionStorage.getItem(SESSION_KEY);
    if (!saved) return null;
    const parsed = JSON.parse(saved);
    const c = parsed.cond;
    // 구버전 상태이면 버린다
    if (!c || !c.region || !Array.isArray(c.companions) || !Array.isArray(c.styles)) {
      sessionStorage.removeItem(SESSION_KEY);
      return null;
    }
    return parsed;
  } catch {
    sessionStorage.removeItem(SESSION_KEY);
    return null;
  }
}

function saveSession(state) {
  try {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(state));
  } catch {}
}

export default function App() {
  const saved = loadSession();

  const [screen, setScreen] = useState(saved?.screen || "home");
  const [cond, setCond] = useState(saved?.cond || INITIAL_COND);
  const [places, setPlaces] = useState(saved?.places || []);
  const [courseTitle, setCourseTitle] = useState(saved?.courseTitle || "");
  const [summary, setSummary] = useState(saved?.summary || "");
  const [selectedPlace, setSelectedPlace] = useState(saved?.selectedPlace || null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // 상태 바뀔 때마다 sessionStorage에 저장
  useEffect(() => {
    saveSession({ screen, cond, places, courseTitle, summary, selectedPlace });
  }, [screen, cond, places, selectedPlace]);

  function navigate(to) {
    setScreen(to);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function updateCond(key, value) {
    setCond((prev) => ({ ...prev, [key]: value }));
  }

  async function handleGenerate() {
    if (!cond.region) return;
    setLoading(true);
    setError(null);
    try {
      const data = await fetchRecommendation({
        region: cond.region,
        companion: cond.companions.join(","),
        style: cond.styles.join(","),
        duration: cond.duration,
      });
      setPlaces(data.places || []);
      setCourseTitle(data.courseTitle || "");
      setSummary(data.summary || "");
      navigate("result");
    } catch (err) {
      setError(err.message || "추천을 불러오지 못했습니다.");
      navigate("result");
    } finally {
      setLoading(false);
    }
  }

  function handleSelectPlace(place) {
    setSelectedPlace(place);
    navigate("detail");
  }

  // 코스 생성 중에는 전체 화면 로딩
  if (loading) {
    return <Loading />;
  }

  if (screen === "home") {
    return <Home onStart={() => navigate("condition")} />;
  }

  if (screen === "condition") {
    return (
      <Condition
        cond={cond}
        onChange={updateCond}
        onBack={() => navigate("home")}
        onGenerate={handleGenerate}
        loading={loading}
        error={error}
      />
    );
  }

  if (screen === "result") {
    return (
      <Result
        places={places}
        courseTitle={courseTitle}
        summary={summary}
        cond={cond}
        onBack={() => navigate("condition")}
        onReset={() => navigate("condition")}
        onSelectPlace={handleSelectPlace}
        error={error}
      />
    );
  }

  if (screen === "detail" && selectedPlace) {
    return (
      <Detail
        place={selectedPlace}
        onBack={() => navigate("result")}
      />
    );
  }

  return <Home onStart={() => navigate("condition")} />;
}
