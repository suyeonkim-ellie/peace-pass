# 🚀 배포 가이드 (CI/CD)

GitHub `main` push → Cloud Build 트리거 1개 → 백엔드(Cloud Run) + 프론트(Firebase Hosting) 자동 배포.

- **프로젝트 ID**: `knu-jerry-bangjeongho833`
- **프로젝트 번호**: `453977595295`
- **리전**: `asia-northeast3` (서울)
- **백엔드 URL**: https://dmz-453977595295.asia-northeast3.run.app
- **프론트 URL**: https://knu-jerry-bangjeongho833.web.app

빌드 정의는 루트 [`cloudbuild.yaml`](./cloudbuild.yaml).

---

## 사전 설정 (최초 1회만)

아래는 한 번만 하면 됩니다. 이후엔 push만 하면 자동 배포돼요.

### 1단계 — API 활성화
```bash
gcloud config set project knu-jerry-bangjeongho833

gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  firebasehosting.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com
```

### 2단계 — Firebase 빌더 이미지 빌드
`cloudbuild.yaml`의 ④단계에서 쓰는 `firebase` 명령용 이미지. (공식 community 빌더)
```bash
git clone https://github.com/GoogleCloudPlatform/cloud-builders-community
cd cloud-builders-community/firebase
gcloud builds submit --project knu-jerry-bangjeongho833 .
cd ../..
```
→ `gcr.io/knu-jerry-bangjeongho833/firebase` 이미지 생성됨.

### 3단계 — Gemini 키를 Secret Manager에 저장 ⚠️ 중요
CI/CD에선 `.env`가 GitHub에 없으므로(=`.gitignore`), Gemini 키를 시크릿으로 주입해야 함.
```bash
# 실제 키 값으로 교체
echo -n "여기에_GEMINI_API_KEY" | \
  gcloud secrets create gemini-api-key --data-file=-

# (키 갱신 시)
# echo -n "새키" | gcloud secrets versions add gemini-api-key --data-file=-
```

### 4단계 — Cloud Build 서비스 계정에 권한 부여
Cloud Build가 배포·시크릿 접근을 할 수 있게. (서비스 계정: `453977595295@cloudbuild.gserviceaccount.com`)

```bash
PROJECT=knu-jerry-bangjeongho833
CB_SA=453977595295@cloudbuild.gserviceaccount.com

# Cloud Run 배포
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$CB_SA" --role="roles/run.admin"

# Cloud Run 런타임 서비스계정 사용 권한
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$CB_SA" --role="roles/iam.serviceAccountUser"

# 컨테이너 이미지 저장(Artifact Registry) + 소스 업로드(Storage)
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$CB_SA" --role="roles/artifactregistry.admin"
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$CB_SA" --role="roles/storage.admin"

# Firebase Hosting 배포
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$CB_SA" --role="roles/firebasehosting.admin"

# Secret Manager 읽기 (Gemini 키)
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$CB_SA" --role="roles/secretmanager.secretAccessor"
```

> 💡 최신 프로젝트는 Cloud Build가 **Compute 기본 SA**(`453977595295-compute@developer.gserviceaccount.com`)를 쓸 수도 있음.
> 빌드 로그에 권한 오류가 나면 위 `CB_SA`를 그 주소로 바꿔 다시 부여.

### 5단계 — Cloud Run 런타임 SA에 Secret 접근 권한
실제로 컨테이너 안에서 시크릿을 읽는 건 Cloud Run의 런타임 SA임.
```bash
gcloud secrets add-iam-policy-binding gemini-api-key \
  --member="serviceAccount:453977595295-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```
(Cloud Run이 다른 SA를 쓰면 그 주소로 교체)

### 6단계 — Cloud Build 트리거 생성
GCP 콘솔이 가장 쉬움:
1. **Cloud Build → 트리거 → 트리거 만들기**
2. **소스**: GitHub 저장소 연결 (`BANG-JEONGHO/peace-path`)
3. **이벤트**: `push to a branch`, 브랜치 `^main$`
4. **구성**: `Cloud Build 구성 파일`, 위치 `/cloudbuild.yaml`
5. 저장

CLI로도 가능:
```bash
gcloud builds triggers create github \
  --name=peace-path-deploy \
  --repo-name=peace-path --repo-owner=BANG-JEONGHO \
  --branch-pattern='^main$' \
  --build-config=cloudbuild.yaml
```

---

## 이후 운영

```bash
git add . && git commit -m "변경" && git push
```
→ 끝. Cloud Build가 자동으로 백엔드+프론트 배포.

**진행 상황 확인**: GCP 콘솔 → Cloud Build → 기록

---

## 수동 배포 (CI/CD 없이, 급할 때)

**백엔드**
```bash
cd backend
gcloud run deploy dmz --source . --region asia-northeast3 \
  --allow-unauthenticated \
  --set-env-vars "FIRESTORE_DATABASE=dmz-store,PLACE_COLLECTION=places,RELATION_COLLECTION=placeRelations" \
  --set-secrets "GEMINI_API_KEY=gemini-api-key:latest"
```

**프론트**
```bash
cd frontend-react
VITE_API_URL=https://dmz-453977595295.asia-northeast3.run.app npm run build
firebase deploy --only hosting
```

---

## 트러블슈팅

| 증상 | 원인 / 해결 |
|---|---|
| 추천은 되는데 reason·visitTip이 비어있음 | `GEMINI_API_KEY` 미주입. 3·5단계 확인 |
| 빌드 중 `permission denied` | 4단계 권한 부족. 오류 메시지의 SA 주소로 권한 재부여 |
| `gcr.io/.../firebase` not found | 2단계 빌더 이미지 안 만듦 |
| 프론트는 떴는데 API 호출 실패 | `cloudbuild.yaml`의 `VITE_API_URL`이 실제 백엔드 URL인지 확인 |
| Firestore 접근 거부 | Cloud Run 런타임 SA에 `roles/datastore.user` 부여 |
