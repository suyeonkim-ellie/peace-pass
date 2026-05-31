# backend/scripts

추천 로직(런타임)과 데이터 구축(시딩) 스크립트 모음.

## 🟢 런타임 필수 (Cloud Run 배포 시 함께 올라감)

`backend/main.py` 가 import 하는 모듈. 이게 없으면 API가 동작하지 않는다.

| 파일 | 역할 |
|---|---|
| `config.py` | 환경변수·상수 (컬렉션명, 스타일/동행자 매핑, 기간별 규칙, 지역 그룹) |
| `firestore_v6_repo.py` | Firestore v6 읽기/쓰기 래퍼 |
| `geo_utils.py` | 좌표 거리 계산, 동선 정렬, 일자 분할 |
| `dry_run_recommendation_v6.py` | 추천 알고리즘 (장소 점수화 → 코스 후보 생성 → 최적 코스 선정) |

## 🟡 데이터 구축 / 시딩 (최초 1회 또는 데이터 갱신 시 실행)

Firestore에 장소·관계 데이터를 채우는 파이프라인. 런타임에는 불필요하지만 데이터 재현에 필요.

| 파일 | 역할 |
|---|---|
| `tourapi_client.py` | 한국관광공사 TourAPI 클라이언트 |
| `place_mapper.py` | TourAPI 원본 → 장소 문서 변환 |
| `seed_recommendation_data.py` | 지역별 장소 수집·저장 |
| `seed_related_by_region.py` | 지역 내 연관 관계 생성 |
| `schema_v6_mapper.py` | v5 스키마 → v6 스키마 변환 |
| `migrate_v5_to_v6_places.py` | v5 장소 → v6 컬렉션 마이그레이션 |
| `seed_place_relations_v6.py` | v6 장소 간 거리·관계 저장 |
| `build_embeddings_v6.py` | Gemini 임베딩 벡터 생성 |
| `embedding_client.py` | 임베딩 API 클라이언트 |
| `candidate_context_builder_v6.py` | RAG 컨텍스트 빌더 |

## 🔵 LLM 하이브리드 플래너 (실험 / 선택)

Gemini로 코스 설명·계획을 생성하는 별도 실험. 현재 API는 `main.py` 안에서 직접 Gemini를 호출하므로 배포에는 불필요.

| 파일 | 역할 |
|---|---|
| `plan_course_with_gemini_v6.py` | Gemini 코스 플래닝 |
| `llm_hybrid_planner_v6.py` | 규칙+LLM 하이브리드 플래너 |
| `llm_course_writer_v6.py` | 코스 설명 작성 |
| `explain_course_with_gemini_v6.py` | 코스 근거 설명 생성 |

## ⚪ 유틸 (검사 / 초기화)

| 파일 | 역할 |
|---|---|
| `inspect_v6_firestore.py` | v6 컬렉션 내용 점검 |
| `validate_recommendation_data.py` | 데이터 유효성 검증 |
| `reset_v6_collections.py` | v6 컬렉션 초기화 (주의) |
| `clean_existing_firestore.py` | 기존 데이터 정리 (주의) |
| `firestore_repo.py` | v5 Firestore 래퍼 (시딩 스크립트 일부가 의존) |

## 실행 방법

```bash
cd backend/scripts
cp .env.example .env      # 값 채우기
pip install -r requirements-data.txt   # 데이터 스크립트용
python seed_recommendation_data.py --region 파주
```
