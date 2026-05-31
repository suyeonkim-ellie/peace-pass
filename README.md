# 🕊️ Peace Path — DMZ 여행 코스 추천 서비스

조건(지역·동행자·스타일·기간)을 선택하면 AI가 DMZ 맞춤 여행 코스를 추천하고,
Gemini가 장소별 추천 이유·방문 팁을 실시간으로 작성해 지도와 함께 보여주는 모바일 웹 서비스.

## 구성

```
.
├── backend/              # FastAPI + Firestore + Gemini (Cloud Run 배포)
│   ├── main.py           # API 엔드포인트
│   ├── Dockerfile
│   ├── requirements.txt
│   └── scripts/          # 추천 로직 + 데이터 시딩 (scripts/README.md 참고)
└── frontend-react/       # React (Vite) 모바일 웹
```

## 기술 스택

| 영역 | 기술 |
|---|---|
| 프론트엔드 | React 18, Vite, Leaflet (지도) |
| 백엔드 | Python, FastAPI |
| DB | Google Cloud Firestore |
| AI | Google Gemini 2.5 Flash |
| 배포 | Google Cloud Run |
| 데이터 | 한국관광공사 TourAPI |

## API

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/health` | 헬스 체크 |
| GET | `/api/recommend` | 코스 추천 (`region`, `companion`, `style`, `duration`) |
| GET | `/api/place` | 지역별 장소 목록 (`region`) |

---

## 로컬 실행

### 백엔드
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp scripts/.env.example scripts/.env   # 값 채우기 (아래 환경변수 참고)
gcloud auth application-default login  # Firestore 접근용
uvicorn main:app --reload --port 8080
```

### 프론트엔드
```bash
cd frontend-react
npm install
npm run dev        # http://localhost:3000
```
- 백엔드 주소는 `VITE_API_URL` 환경변수로 지정. 미지정 시 배포된 Cloud Run URL을 기본 사용.

---

## ☁️ 배포 (Google Cloud)

> **CI/CD 자동 배포**(GitHub push → 백엔드+프론트 자동 배포)는 [`DEPLOY.md`](./DEPLOY.md) 참고.
> 아래는 수동 배포 / 구조 이해용 요약.

### 1. 사전 준비
```bash
gcloud config set project <PROJECT_ID>
gcloud services enable run.googleapis.com cloudbuild.googleapis.com firestore.googleapis.com
```

### 2. 백엔드 → Cloud Run
```bash
cd backend
gcloud run deploy dmz \
  --source . \
  --region asia-northeast3 \
  --allow-unauthenticated \
  --set-env-vars "FIRESTORE_DATABASE=dmz-store,PLACE_COLLECTION=places,RELATION_COLLECTION=placeRelations"
```
- `GEMINI_API_KEY` 는 보안상 환경변수/Secret Manager로 주입 (`.env` 커밋 금지).
- Cloud Run 서비스 계정에 Firestore 접근 권한(`roles/datastore.user`) 필요.

### 3. 프론트엔드 → 정적 호스팅
```bash
cd frontend-react
npm run build      # dist/ 생성
```
`dist/` 를 Firebase Hosting / Cloud Storage+CDN / Vercel 중 택일해 배포.
빌드 시 백엔드 주소 주입:
```bash
VITE_API_URL=https://<백엔드-cloud-run-url> npm run build
```

### 4. Cloud Build 자동 배포 (선택)
GitHub 연동 후 트리거를 만들면 push 시 자동 빌드·배포 가능.
- 백엔드: `backend/` 변경 시 `gcloud run deploy --source`
- 프론트: `frontend-react/` 변경 시 `npm run build` → 호스팅 업로드

---

## 환경변수

`backend/scripts/.env.example` 참고. 주요 항목:

| 변수 | 설명 |
|---|---|
| `PROJECT_ID` | GCP 프로젝트 ID |
| `FIRESTORE_DATABASE` | Firestore DB ID (예: `dmz-store`) |
| `PLACE_COLLECTION` | 장소 컬렉션 (`places`) |
| `RELATION_COLLECTION` | 관계 컬렉션 (`placeRelations`) |
| `GEMINI_API_KEY` | Gemini API 키 (**커밋 금지**) |
| `GEMINI_MODEL` | 모델명 (`gemini-2.5-flash`) |
| `TOUR_API_KEY` | 한국관광공사 TourAPI 키 (시딩용, **커밋 금지**) |

> ⚠️ `.env`, `env`, GCP 키 파일은 `.gitignore` 처리됨. 절대 커밋하지 말 것.
