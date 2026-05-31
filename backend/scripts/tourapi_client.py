from __future__ import annotations

# 실행 위치가 프로젝트 루트이든 backend/scripts이든 import가 깨지지 않게 한다.
from pathlib import Path
import sys
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import hashlib
import json
import time
from typing import Any, Dict, List
from urllib.parse import unquote

import requests

from config import (
    DEBUG_RAW_KEYS,
    MOBILE_APP,
    MOBILE_OS,
    TOUR_API_429_COOLDOWN_SECONDS,
    TOUR_API_CACHE_DIR,
    TOUR_API_CACHE_ENABLED,
    TOUR_API_KEY,
    TOUR_API_MAX_RETRIES,
    TOUR_API_RETRY_BACKOFF_SECONDS,
    TOUR_API_SLEEP_SECONDS,
    TOUR_API_TIMEOUT,
)


class TourApiError(RuntimeError):
    pass


class TourApiClient:
    KOR_BASE = "https://apis.data.go.kr/B551011/KorService2"
    REL_BASE = "https://apis.data.go.kr/B551011/TarRlteTarService1"

    def __init__(self) -> None:
        if not TOUR_API_KEY:
            raise TourApiError(".env의 TOUR_API_KEY가 비어 있습니다.")
        # 공공데이터포털에서 Encoding 키를 넣어도 한 번 풀어서 요청한다.
        self.service_key = unquote(TOUR_API_KEY)
        self.session = requests.Session()
        self.cache_dir = (_SCRIPT_DIR / TOUR_API_CACHE_DIR)
        if TOUR_API_CACHE_ENABLED:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _base_params(self, num_of_rows: int = 20, page_no: int = 1) -> Dict[str, Any]:
        return {
            "serviceKey": self.service_key,
            "MobileOS": MOBILE_OS,
            "MobileApp": MOBILE_APP,
            "_type": "json",
            "numOfRows": num_of_rows,
            "pageNo": page_no,
        }

    def _cache_path(self, base: str, operation: str, merged: Dict[str, Any]) -> Path:
        # serviceKey는 캐시 키에서 제거한다. API 키가 파일명/내용에 노출되지 않게 한다.
        safe_params = {k: v for k, v in merged.items() if k != "serviceKey"}
        payload = json.dumps({"base": base, "operation": operation, "params": safe_params}, ensure_ascii=False, sort_keys=True)
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{operation}_{digest}.json"

    def _load_cache(self, path: Path) -> Dict[str, Any] | None:
        if not TOUR_API_CACHE_ENABLED or not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def _save_cache(self, path: Path, data: Dict[str, Any]) -> None:
        if not TOUR_API_CACHE_ENABLED:
            return
        try:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def _get(self, base: str, operation: str, params: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{base}/{operation}"
        params = dict(params)
        merged = self._base_params(
            num_of_rows=int(params.pop("numOfRows", 20)),
            page_no=int(params.pop("pageNo", 1)),
        )
        merged.update({k: v for k, v in params.items() if v is not None and v != ""})

        cache_path = self._cache_path(base, operation, merged)
        cached = self._load_cache(cache_path)
        if cached is not None:
            return cached

        last_error: Exception | None = None
        for attempt in range(1, TOUR_API_MAX_RETRIES + 1):
            try:
                # 모든 요청 사이에 기본 대기 시간을 둔다. 429 방지의 핵심은 속도 제한이다.
                time.sleep(TOUR_API_SLEEP_SECONDS)
                resp = self.session.get(url, params=merged, timeout=TOUR_API_TIMEOUT)

                if resp.status_code == 429:
                    retry_after = resp.headers.get("Retry-After")
                    try:
                        wait_s = float(retry_after) if retry_after else TOUR_API_429_COOLDOWN_SECONDS
                    except ValueError:
                        wait_s = TOUR_API_429_COOLDOWN_SECONDS
                    raise TourApiError(f"TourAPI 일시 오류 HTTP 429; cooldown={wait_s}s")

                if resp.status_code in (500, 502, 503, 504):
                    raise TourApiError(f"TourAPI 일시 오류 HTTP {resp.status_code}")
                if resp.status_code != 200:
                    raise TourApiError(f"TourAPI HTTP {resp.status_code}: {resp.text[:300]}")
                try:
                    data = resp.json()
                except Exception as exc:
                    raise TourApiError(f"TourAPI JSON 파싱 실패: {resp.text[:300]}") from exc

                self._save_cache(cache_path, data)
                return data

            except (requests.exceptions.ConnectTimeout, requests.exceptions.ReadTimeout, requests.exceptions.ConnectionError, requests.exceptions.Timeout, TourApiError) as exc:
                last_error = exc
                if attempt >= TOUR_API_MAX_RETRIES:
                    break
                msg = str(exc)
                if "HTTP 429" in msg:
                    # 429는 일반 timeout보다 더 길게 쉬어야 한다.
                    sleep_s = TOUR_API_429_COOLDOWN_SECONDS * attempt
                else:
                    sleep_s = TOUR_API_RETRY_BACKOFF_SECONDS * attempt
                print(f"  [WARN] TourAPI 재시도 {attempt}/{TOUR_API_MAX_RETRIES}: operation={operation}, wait={sleep_s}s, error={exc}")
                time.sleep(sleep_s)

        raise TourApiError(f"TourAPI 호출 실패: operation={operation}, attempts={TOUR_API_MAX_RETRIES}, error={last_error}")

    @staticmethod
    def _items(data: Dict[str, Any]) -> List[Dict[str, Any]]:
        try:
            item = data["response"]["body"]["items"]["item"]
        except Exception:
            return []
        if isinstance(item, list):
            return [x for x in item if isinstance(x, dict)]
        if isinstance(item, dict):
            return [item]
        return []

    @staticmethod
    def debug_keys(label: str, rows: List[Dict[str, Any]]) -> None:
        if DEBUG_RAW_KEYS and rows:
            keys = sorted({k for row in rows[:3] for k in row.keys()})
            print(f"[RAW_KEYS] {label}: {keys}")

    def search_keyword(self, keyword: str, num_of_rows: int = 20) -> List[Dict[str, Any]]:
        data = self._get(
            self.KOR_BASE,
            "searchKeyword2",
            {"keyword": keyword, "arrange": "A", "numOfRows": num_of_rows},
        )
        rows = self._items(data)
        self.debug_keys(f"KorService2/searchKeyword2 keyword={keyword}", rows)
        return rows

    def detail_common(self, content_id: str, content_type_id: str | None = None) -> Dict[str, Any]:
        rows = self._items(
            self._get(
                self.KOR_BASE,
                "detailCommon2",
                {
                    "contentId": content_id,
                    "contentTypeId": content_type_id,
                    "defaultYN": "Y",
                    "firstImageYN": "Y",
                    "areacodeYN": "Y",
                    "catcodeYN": "Y",
                    "addrinfoYN": "Y",
                    "mapinfoYN": "Y",
                    "overviewYN": "Y",
                    "numOfRows": 10,
                },
            )
        )
        self.debug_keys(f"KorService2/detailCommon2 contentId={content_id}", rows)
        return rows[0] if rows else {}

    def detail_intro(self, content_id: str, content_type_id: str | None = None) -> Dict[str, Any]:
        rows = self._items(
            self._get(
                self.KOR_BASE,
                "detailIntro2",
                {"contentId": content_id, "contentTypeId": content_type_id, "numOfRows": 10},
            )
        )
        self.debug_keys(f"KorService2/detailIntro2 contentId={content_id}", rows)
        return rows[0] if rows else {}

    def detail_images(self, content_id: str, image_yn: str = "Y") -> List[Dict[str, Any]]:
        rows = self._items(
            self._get(
                self.KOR_BASE,
                "detailImage2",
                {"contentId": content_id, "imageYN": image_yn, "subImageYN": "Y", "numOfRows": 20},
            )
        )
        self.debug_keys(f"KorService2/detailImage2 contentId={content_id}", rows)
        return rows


    def related_by_keyword(self, keyword: str, num_of_rows: int = 30) -> List[Dict[str, Any]]:
        data = self._get(
            self.REL_BASE,
            "searchKeyword1",
            {"keyword": keyword, "numOfRows": num_of_rows},
        )
        rows = self._items(data)
        self.debug_keys(f"TarRlteTarService1/searchKeyword1 keyword={keyword}", rows)
        return rows
