# CI · Publish · Promote 워크플로 설명 (`ci-build-promote-publish.yml`)

이 문서는 `.github/workflows/ci-build-promote-publish.yml`의 구조와 각 설정·단계의 역할, 그리고 이 워크플로의 마지막 단계인 **승격(promotion)** 이 무엇인지 정리한 문서입니다.

---

## 1. 승격(Promotion)이란?

### 1.1 한 줄 정의

**승격 = 한 환경에서 검증된 "같은 이미지"를 다음 환경으로 올리는 것.**
새로 빌드하지 않고, **어느 이미지를 쓸지 가리키는 설정값(태그)만 바꿉니다.**

```
          빌드는 딱 1번
              │
   ghcr.io/…/todo-lab:3f2a9c1…   ← 커밋 SHA 태그 (불변)
              │
     ┌────────┼────────────────┐
     ▼        ▼                ▼
    dev  ──승격──▶  stg  ──승격──▶  prod
 (자동 PR)     (수동 실행 PR)    (수동 실행 PR)
```

### 1.2 왜 "다시 빌드" 하지 않고 "승격" 하나?

| 방식 | 문제 / 장점 |
|---|---|
| 환경마다 새로 빌드 | 빌드 시점의 의존성 버전 · 베이스 이미지가 달라질 수 있다 → **dev 에서 확인한 것 ≠ prod 에서 도는 것** |
| **한 번 빌드 → 승격** | dev · stg · prod 가 **바이트 단위로 같은 이미지** → dev/stg 의 검증 결과를 prod 에 그대로 믿을 수 있다 (*Build once, deploy many*) |

### 1.3 GitOps 에서 승격이 일어나는 곳

이 실습은 저장소가 두 개입니다.

| 저장소 | 담는 것 | 누가 바꾸나 |
|---|---|---|
| App 저장소 (`todo-lab9`) | 소스 코드 · Dockerfile · 이 워크플로 | 개발자 PR |
| Config 저장소 (`todo-lab-config_kustomize` 또는 `todo-lab-config_helm`) | 쿠버네티스 매니페스트 — "각 환경에 **어떤 이미지 태그**를 띄울지" (둘 중 하나를 `env.CONFIG_REPO` 로 선택, 9절) | **승격 PR** |

승격은 Config 저장소에서 **이미지 태그 한 줄을 바꾸는 PR** 입니다. 저장소 종류에 따라 바뀌는 파일이 다릅니다.

| Config 저장소 | 바뀌는 파일 | 바뀌는 줄 |
|---|---|---|
| `todo-lab-config_kustomize` | `overlays/<env>/kustomization.yaml` | `images[].newTag` |
| `todo-lab-config_helm` | `envs/<env>/values.yaml` | `image.tag` |

```diff
 # Kustomize — overlays/<env>/kustomization.yaml
 images:
   - name: ghcr.io/cstpeace0191/todo-lab
-    newTag: 1b7e0d4c…          # 이전 이미지
+    newTag: 3f2a9c1e…          # 승격할 이미지 (커밋 SHA)
```

```diff
 # Helm — envs/<env>/values.yaml
 image:
-  tag: "1b7e0d4c…"             # 이전 이미지
+  tag: "3f2a9c1e…"             # 승격할 이미지 (커밋 SHA)
```

이 PR 이 **머지**되면 클러스터 안의 **Argo CD** 가 Config 저장소의 변경을 감지(Pull)해서 해당 환경을 새 이미지로 동기화합니다. 워크플로는 클러스터에 접속하지 않습니다 — 클러스터 자격 증명이 GitHub 에 없습니다.

### 1.4 승격을 PR 로 하면 얻는 것

- **승인**: Config 저장소에 브랜치 보호(리뷰 필수)를 걸면 prod 배포에 사람의 승인이 자동으로 들어갑니다.
- **이력**: "언제 · 누가 · 어떤 이미지를 · 어느 환경에" 가 PR · 커밋 기록으로 남습니다.
- **롤백**: 승격 PR 의 머지 커밋을 `git revert` → `newTag`가 이전 SHA 로 돌아감 → Argo CD 가 이전 이미지로 동기화. 이전 이미지가 ghcr.io 에 그대로 있으므로 다시 빌드할 필요가 없습니다.

### 1.5 왜 태그는 커밋 SHA 여야 하나?

워크플로는 태그 2개를 push 합니다.

| 태그 | 성격 | 용도 |
|---|---|---|
| `:<커밋 SHA>` | **불변** — 한 번 붙으면 다른 이미지를 가리키지 않음 | 승격 · 롤백 |
| `:main` | **움직임** — 항상 main 의 최신 이미지 | 사람이 확인용으로 pull, 첫 승격 전 초기값 |

`newTag: main` 처럼 움직이는 태그로 승격하면 Config 저장소의 내용이 바뀌지 않으므로 Argo CD 가 변경을 감지하지 못하고, "prod 에 지금 무엇이 떠 있는지" 와 "되돌릴 이전 버전" 도 알 수 없게 됩니다.

---

## 2. 전체 실행 흐름

이 워크플로는 이전의 `ci.yml`(검사)과 `build-and-promote.yml`(빌드 · 승격)을 하나로 합친 것입니다. **검사가 모두 통과한 뒤에만 빌드하고, 이미지는 단 한 번만 빌드하며, 스모크 테스트를 통과한 "바로 그 이미지" 를 push · 승격** 합니다.

```mermaid
flowchart LR
    CI0["check-inputs<br/>(수동 실행만)"] --> B1["backend (3.13)"]
    CI0 --> B2["backend (3.14)"]
    CI0 --> C["client"]
    B1 --> D["docker<br/>빌드 1회 + 스모크"]
    B2 --> D
    C --> D
    D -- "image.tar (아티팩트)" --> P["publish<br/>ghcr.io push"]
    P --> PR["promote<br/>Config 저장소 PR"]
    CI0 -. "image_tag 지정 시<br/>바로" .-> PR
    PR -- "사람이 머지" --> ARGO["Argo CD<br/>(클러스터 안)"]
```

### 이벤트별로 실행되는 job

| 이벤트 | check-inputs | backend · client · docker | publish | promote |
|---|---|---|---|---|
| `pull_request` | – | ✅ (필수 검사) | – | – |
| `push` (main) | – | ✅ | ✅ | ✅ → **dev** |
| `workflow_dispatch`, `image_tag` 비움, `target_env=dev` | ✅ | ✅ | ✅ | ✅ → **dev** |
| `workflow_dispatch`, `image_tag` 비움, `target_env=stg\|prod` | ❌ **실패** | – | – | – |
| `workflow_dispatch`, `image_tag=<SHA>` | ✅ | – (검사 · 빌드 생략) | – | ✅ → **target_env** |

- PR 에서는 이미지를 push 하지도, 승격하지도 않습니다. 검사(필수 검사 4개)만 합니다.
- stg · prod 에는 **dev 에서 검증한 SHA 를 지정해야만** 승격할 수 있습니다.

---

## 3. 워크플로 전역 설정

### `on` (트리거)
```yaml
on:
  pull_request:
  push:
    branches: [main]
  workflow_dispatch:
    inputs:
      target_env: { type: choice, options: [dev, stg, prod], default: dev }
      image_tag:  { type: string, required: false, default: "" }
```
- `pull_request`: 모든 PR 생성 · 갱신 시 — 필수 검사.
- `push` (main): PR 머지 후 — 검사 → 빌드 → push → dev 승격.
- `workflow_dispatch`: Actions 탭 **Run workflow** 버튼. `target_env`는 드롭다운이라 오타가 들어올 수 없습니다.
- **`paths` 필터를 쓰지 않습니다.** 이 워크플로의 job 4개가 브랜치 보호의 필수 검사이므로, `paths`로 건너뛰면 PR 이 영원히 대기(`Expected — Waiting for status to be reported`)합니다. 그 대가로 README 만 바뀐 main push 에도 빌드 · 승격이 일어납니다. 내용이 같은 이미지라도 커밋 SHA 가 다르므로 새 승격 PR 이 생깁니다.

### `permissions` (권한)
```yaml
permissions: {}
```
워크플로 기본 권한을 모두 비우고 job 마다 필요한 것만 줍니다.

| job | 권한 | 이유 |
|---|---|---|
| check-inputs | `{}` | 입력값 검사만 |
| backend · client · docker | `contents: read` | 체크아웃만. **PR 코드가 도는 job 에는 push 권한이 없다** |
| publish | `packages: write` | ghcr.io push — 이 job 에만 |
| promote | `{}` | `GITHUB_TOKEN`을 쓰지 않음. Config 저장소용 PAT(`CONFIG_REPO_TOKEN`)만 사용 |

### `concurrency` (동시성 제어)
```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}
```
- **PR**: 같은 PR 에 새 커밋이 오면 이전 실행을 취소 — 러너 절약.
- **main · 수동 실행**: 취소하지 않고 **대기** — 승격 PR 이 커밋 순서대로 만들어집니다. 승격은 중간에 취소되면 안 되는 작업입니다.

### `env` (공통 값)
```yaml
env:
  IMAGE: ghcr.io/cstpeace0191/todo-lab
  #CONFIG_REPO: cstpeace0191/todo-lab-config_kustomize
  CONFIG_REPO: cstpeace0191/todo-lab-config_helm
```
- `IMAGE`: **태그 없이 이름만** 씁니다 (`:main`, `:prod` 를 붙이면 `…:main:<SHA>` 같은 잘못된 이름이 됨). Config 저장소의 이미지 이름과 **정확히 같아야** 합니다.
  - Kustomize: `base/deployment.yaml` 이미지와 `overlays/*/kustomization.yaml` 의 `images[].name`
  - Helm: `charts/todo-app/values.yaml` 의 `image.repository`
- `CONFIG_REPO`: 승격 PR 을 올릴 Config 저장소. **하나만 활성화**하고, 구조(Kustomize · Helm)는 promote 가 자동으로 판별합니다 (9절).
- 실습 시 `cstpeace0191`을 **자신의 GitHub 계정**으로 바꾸고, Config 저장소 쪽 이름도 함께 바꿉니다.

---

## 4. Job 상세 설명

### 4.0 `check-inputs` — 수동 실행 입력 검사
- **실행 조건**: `workflow_dispatch` 일 때만. PR · push 에서는 `skipped`.
- **검사 내용**
  - `image_tag` 비움 → `target_env`가 **dev 가 아니면 실패**. 새 빌드를 stg · prod 로 곧장 올리지 못하게 막습니다.
  - `image_tag` 지정 → **16진수 7~40자(커밋 SHA 형식)** 가 아니면 실패. `main`, `latest` 같은 움직이는 태그 · 오타 · 명령 주입을 막습니다.
- 입력값은 `${{ }}`로 스크립트에 직접 넣지 않고 `env`를 거쳐 `$IMAGE_TAG`로 씁니다 (스크립트 주입 방지, Lab 3).
- 여기서 실패하면 뒤의 모든 job 이 실행되지 않으므로 **러너 시간을 쓰기 전에** 잘못된 요청을 거릅니다.

### 4.1 `backend (3.13)` · `backend (3.14)` — 백엔드 검사
- **실행 조건**
  ```yaml
  needs: check-inputs
  if: ${{ !cancelled() && needs.check-inputs.result != 'failure' && (github.event_name != 'workflow_dispatch' || inputs.image_tag == '') }}
  ```
  - `needs`로 묶인 job 은 앞 job 이 `skipped`면 기본적으로 같이 건너뜁니다. PR · push 에서는 check-inputs 가 `skipped`이므로 `!cancelled()`를 넣어 **그래도 실행**되게 합니다.
  - 기존 이미지 승격(`image_tag` 지정)일 때는 검사할 코드가 없으므로 건너뜁니다.
- **매트릭스**: `python: ["3.13", "3.14"]` → job 2개가 병렬 실행 (`Dockerfile` 은 3.14). `fail-fast: false`로 한 버전이 실패해도 다른 버전을 끝까지 확인합니다.
- **실행 환경**: `ubuntu-latest`, 제한 시간 15분, 기본 작업 디렉터리 `backend/`.
- **단계**
  1. 체크아웃 (`persist-credentials: false`) · Python 설정 (`pip` 캐시 키는 `backend/requirements.txt`)
  2. `pip install -r requirements.txt` — 테스트 · 린트 도구(pytest · pytest-cov · ruff)도 이 파일에 있어야 합니다.
  3. **Lint** `ruff check . --output-format github` — 코드를 실행하지 않고 읽어서 문법 오류 · 미사용 import 등을 찾음. PR 화면 해당 줄에 주석 표시. 규칙 · 파일별 예외는 `backend/pyproject.toml` 의 `[tool.ruff]` 를 따릅니다.
  4. **Test** `pytest --cov … --cov-fail-under=80` — 테스트를 실제로 실행하고 커버리지가 80% 미만이면 실패 (측정 범위는 `[tool.coverage.run]`, `postgres.py` 제외). `set -o pipefail`로 `| tee` 뒤에서 `pytest` 가 실패해도 종료 코드가 0 으로 묻히지 않게 합니다.
  5. **Job Summary** — `pytest.txt` 마지막 15줄. 앞 단계에서 실패해 파일이 없으면 안내 문구를 출력합니다.
  6. **커버리지 아티팩트** `coverage-3.13` · `coverage-3.14` — 파일이 없으면 조용히 건너뜀(`if-no-files-found: ignore`). 실제 원인(앞 단계 실패)을 가리는 2차 경고를 막습니다.

### 4.2 `client` — 프론트엔드 검사
- **실행 조건**: backend 와 같습니다.
- **실행 환경**: `ubuntu-latest`, 제한 시간 10분, 기본 작업 디렉터리 `client/`.
- **단계**
  1. 체크아웃 · Node 22 설정 — `Dockerfile` 의 `node:22-slim` 과 맞춤. `npm` 캐시 키는 `client/package-lock.json`.
  2. `npm ci --ignore-scripts` — lock 에 고정된 버전 그대로 설치하고, 패키지의 `postinstall` 같은 임의 스크립트 실행을 막아 공급망 공격을 줄입니다.
  3. `npm run lint` (ESLint) → `npm run typecheck` (`tsc -b`) → `npm run build` (`tsc -b && vite build && node copy-build.js`, 결과는 `backend/src/static` 으로 복사).

### 4.3 `docker` — 이미지 빌드 (단 1회) + 스모크 테스트
- **실행 조건**
  ```yaml
  needs: [backend, client]
  if: ${{ !cancelled() && needs.backend.result == 'success' && needs.client.result == 'success' }}
  ```
  - 세 검사 job 이 **모두 성공**해야 실행 → **테스트 성공 후에만 빌드**.
  - `if`를 생략하면 안 됩니다. 기본 조건 `success()`는 `needs` 체인 **위쪽 전체**를 보기 때문에, PR · push 에서 `check-inputs`가 `skipped`이면 backend · client 가 성공해도 docker 가 같이 `skipped` 됩니다. 그러면 publish · promote 도 건너뛰어 **이미지가 게시되지 않고**, 필수 검사 `docker`도 `skipped`(=통과 취급)가 되어 PR 게이트가 무력화됩니다.
- **권한**: `contents: read` — push 권한이 없습니다.
- **단계**
  1. 체크아웃 · Buildx 설정
  2. **빌드** (`docker/build-push-action`)
     - `target: final` — Dockerfile 의 `final` 스테이지는 `test` 스테이지(pytest)를 거치므로 컨테이너 안에서 한 번 더 테스트됩니다.
     - `push: false`, `outputs: type=docker,dest=${{ runner.temp }}/image.tar` — 레지스트리로 보내지 않고 **tar 파일로 저장**합니다.
     - 태그 `:<SHA>` · `:main`을 미리 붙여 둡니다.
     - `cache-from/to: type=gha` — 빌드 레이어를 GitHub Actions 캐시에 저장해 다음 실행(PR 반복 등)을 빠르게 합니다.
  3. **Load** — tar 를 로컬 Docker 에 적재.
  4. **스모크 테스트** — 이미지를 3000번 포트로 띄우고 최대 20초간 `GET /api/greeting`. 응답이 오면 성공, 안 오면 `docker logs` 출력 후 실패.
  5. **publish 에 인계** (PR 제외) — 스모크를 통과한 `image.tar`를 아티팩트 `image`로 업로드 (보관 1일).

### 4.4 `publish` — 검증된 이미지를 그대로 push
- **실행 조건**: `if: ${{ !cancelled() && needs.docker.result == 'success' && github.event_name != 'pull_request' }}` — docker 성공 + PR 이 아닐 때. 같은 이유로 docker 결과를 명시적으로 확인합니다.
- **권한**: `packages: write` — 워크플로에서 이 job 만 레지스트리에 쓸 수 있습니다.
- **단계**: 아티팩트 `image` 다운로드 → `docker load` → ghcr.io 로그인(`GITHUB_TOKEN`) → `docker push :<SHA>` · `docker push :main` → Job Summary 에 게시된 이미지 이름 기록.
- **다시 빌드하지 않습니다.** docker job 에서 스모크 테스트를 통과한 tar 를 그대로 올리므로 **검증한 이미지 = 배포되는 이미지** 가 보장됩니다.

### 4.5 `promote` — Config 저장소에 승격 PR
- **실행 조건**
  ```yaml
  needs: [check-inputs, publish]
  if: ${{ !cancelled() && needs.check-inputs.result != 'failure' && (needs.publish.result == 'success' || (github.event_name == 'workflow_dispatch' && inputs.image_tag != '')) }}
  ```
  - 방금 publish 가 성공했거나 (push · 수동 새 빌드),
  - 수동 실행으로 기존 이미지 SHA 를 지정한 경우 (publish 는 `skipped`).
- **대상 · 태그**
  ```yaml
  TARGET_ENV: ${{ inputs.target_env || 'dev' }}       # push 면 dev
  IMAGE_TAG:  ${{ inputs.image_tag || github.sha }}   # 지정한 SHA, 아니면 방금 push 한 SHA
  ```
- **단계**
  1. **Check image tag** — SHA 형식 재확인 (방어).
  2. **Config 저장소 체크아웃** — `CONFIG_REPO_TOKEN`으로 `config/` 폴더에. `persist-credentials: false`로 PAT 를 `.git/config`에 남기지 않습니다.
  3. **이미지 태그 수정** (`Update image tag`) — Config 저장소의 구조를 보고 자동 판별합니다 (9절).
     - **Helm** (`envs/<env>/values.yaml` 이 있음): `charts/todo-app/values.yaml` 의 `image.repository` 가 `IMAGE` 와 같은지 먼저 확인한 뒤 `image.tag` 를 SHA 로 바꿉니다. 다르면 엉뚱한 이미지로 승격되므로 실패합니다.
     - **Kustomize** (`overlays/<env>/kustomization.yaml` 이 있음): `images[].name == IMAGE` 인 항목이 **정확히 1개**인지 먼저 셉니다. 0개(이름 불일치) · 2개(중복)면 해당 파일에 오류를 표시하고 실패합니다. 이어서 그 항목의 `newTag` 를 SHA 로 바꿉니다.
     - 둘 다 없으면 저장소를 잘못 가리킨 것이므로 실패합니다.
     - `yq`로 **그 한 줄만** 바꿉니다. 다른 줄 · 주석은 그대로라 PR diff 가 한 줄로 깔끔합니다.
  4. **승격 PR 생성**
     - 바뀐 것이 없으면(이미 그 SHA) "이미 `<SHA>` 입니다" 출력 후 성공 종료 — 빈 PR 을 만들지 않습니다.
     - 브랜치 `promote/<env>-<SHA 7자리>` → 커밋(작성자 `github-actions[bot]`) → `gh auth setup-git`(이 step 의 토큰으로만 인증) → push → PR.
     - 제목 `promote(dev): todo-app 3f2a9c1`, 본문에 원본 커밋 링크 · 머지 후 Sync 하면 PostSync Hook 이 이전 단계 앱을 삭제한다는 안내(9.4) · 롤백 방법.

---

## 5. 승격 실습 순서 (dev → stg → prod)

```bash
# 1) 코드 PR 머지 → main push → 자동으로 dev 승격 PR 이 Config 저장소에 생김
gh pr list -R cstpeace0191/todo-lab-config_helm        # promote(dev): todo-app 3f2a9c1  (Kustomize 면 _kustomize)
gh pr merge <번호> -R cstpeace0191/todo-lab-config_helm --squash
#    → Argo CD 가 todo-dev 동기화. dev 에서 동작 확인

# 2) dev 에서 확인한 SHA 를 stg 로 승격 (빌드 없음)
gh workflow run ci-build-promote-publish.yml -f target_env=stg -f image_tag=3f2a9c1e...
#    → promote(stg) PR 리뷰 · 머지 → todo-stg 동기화

# 3) 같은 SHA 를 prod 로
gh workflow run ci-build-promote-publish.yml -f target_env=prod -f image_tag=3f2a9c1e...

# 롤백: 해당 승격 PR 의 머지 커밋을 revert (Config 저장소)
git revert <merge-commit> && git push
```

dev · stg · prod 에 올라간 이미지가 모두 **같은 SHA** 인지 Config 저장소의 `overlays/*/kustomization.yaml`(Kustomize) 또는 `envs/*/values.yaml`(Helm)에서 확인할 수 있습니다.

> Config 저장소에 PostSync Hook 이 설정돼 있으면, stg 를 Sync 하는 순간 `todo-dev` 가, prod 를 Sync 하는 순간 `todo-dev` · `todo-stg` 가 삭제됩니다 (9.4). 그래서 "세 환경이 동시에 떠 있는" 상태는 승격 직전까지만 유지됩니다.

---

## 6. 처음 적용할 때 체크리스트

- [ ] **`ci.yml` · `build-and-promote.yml` 삭제** — 같이 두면 같은 push 에 워크플로가 중복 실행됩니다.
- [ ] 브랜치 보호 필수 검사 등록 — 아래 6.1. job 이름이 `ci.yml` 과 같으므로 기존 규칙이 그대로 유지됩니다.
- [ ] Secret `CONFIG_REPO_TOKEN` 등록 (대상은 `env.CONFIG_REPO` 의 저장소, Contents · Pull requests = Read and write). **저장소를 `_helm` ↔ `_kustomize` 로 바꾸면 PAT 의 대상 저장소 목록도 바꿔야 합니다** (9.5).
- [ ] Config 저장소의 이미지 이름이 `env.IMAGE`와 같음 — Kustomize: `base/deployment.yaml` · `overlays/{dev,stg,prod}/kustomization.yaml`, Helm: `charts/todo-app/values.yaml` 의 `image.repository`.
- [ ] 첫 publish 후 ghcr 패키지 `todo-lab`를 **Public** 으로 전환 (Package settings → Danger Zone → Change visibility). 웹 UI 에서만 가능합니다. 공개해야 클러스터가 imagePullSecret 없이 pull 할 수 있습니다.

### 6.1 브랜치 보호(Branch Protection)와의 연동

이 워크플로가 만드는 4개의 체크 이름을 `main` 브랜치 보호 규칙의 **필수 검사**(`required_status_checks.contexts`)로 등록합니다.

- `backend (3.13)`
- `backend (3.14)`
- `client`
- `docker`

필수 검사가 이 4개이므로 **`paths` 필터를 쓰지 않는 이유**도 여기에 있습니다 (3절 `on`): 필터로 워크플로가 건너뛰어지면 필수 검사가 보고되지 않아 PR 이 영원히 대기합니다.

---

## 7. 자주 만나는 실패와 원인

| 로그 메시지 (실패 job) | 원인 | 해결 |
|---|---|---|
| `stg 승격에는 dev 에서 검증한 image_tag…` (check-inputs) | stg · prod 수동 실행에서 `image_tag`를 비움 | dev 승격 PR 의 SHA 를 입력 |
| `image_tag 는 커밋 SHA 여야 합니다` (check-inputs) | `main` 등 SHA 가 아닌 값 | ghcr.io 또는 승격 PR 에서 SHA 복사 |
| `ruff: command not found` (backend) | `requirements.txt`에 ruff 없음 | 테스트 · 린트 도구를 `requirements.txt`에 포함 |
| `PermissionError: '/etc/todos'` (backend) | SQLite 기본 경로에 러너가 쓸 수 없음 | `backend/spec/conftest.py`로 테스트 DB 를 임시 폴더로 |
| `Required test coverage of 80% not reached` (backend) | 커버리지 80% 미만 | 테스트 추가 |
| 스모크 테스트 20초 초과 (docker) | 컨테이너 기동 실패 | 로그의 `docker logs todo` 출력 확인 |
| `denied: permission_denied` (publish) | 패키지가 다른 저장소에 연결됨 · 권한 없음 | 패키지 설정 *Manage Actions access* 에 이 저장소를 Write 로 추가 |
| 같은 SHA 로 promote 재실행 시 `git push` 거부 (구버전) | 이전 실행이 만든 `promote/<env>-<sha>` 브랜치가 남아 있음 | 현재 워크플로는 봇 브랜치를 `--force` 로 덮어쓰고, 열린 PR 이 있으면 새로 만들지 않고 그 PR 링크만 출력 |
| `Repository not found` / `Bad credentials` (promote) | `CONFIG_REPO_TOKEN` 미등록 · 만료 · 대상 저장소 미포함 | PAT 재발급 후 Secret 갱신 |
| `images[].name 이 '…' 인 항목이 정확히 1개여야` (promote, Kustomize) | `env.IMAGE`와 Config 저장소 이미지 이름 불일치 · 중복 | 두 이름을 똑같이 맞춤 |
| `image.repository('…') 와 env.IMAGE('…') 가 다릅니다` (promote, Helm) | 차트 기본값의 `image.repository` 와 `env.IMAGE` 불일치 | `charts/todo-app/values.yaml` 과 `env.IMAGE` 를 똑같이 맞춤 |
| `… 에 envs/<env>/values.yaml (Helm) 도 overlays/<env>/kustomization.yaml (Kustomize) 도 없습니다` (promote) | `CONFIG_REPO` 가 Config 저장소가 아닌 곳을 가리킴 · 오타 · 구조 변경 | `env.CONFIG_REPO` 확인 |
| backend · client 는 성공인데 docker · publish · promote 가 `skipped`, 패키지 미게시 | job `if`가 생략되어 위쪽 `check-inputs`의 `skipped`가 전파됨 | docker · publish 에 `!cancelled() && needs.<job>.result == 'success'` 조건 명시 (현재 파일에 반영됨) |
| `git push` 거부 (promote) | 같은 SHA · 환경으로 재실행해 `promote/<env>-<SHA>` 브랜치가 이미 존재 | 기존 PR 머지 · 닫고 브랜치 삭제 후 재실행 |
| PR 없이 "이미 `<SHA>` 입니다" | 이미 그 SHA 로 승격되어 있음 | 정상 동작 |

실패 원인은 맨 처음 실패한 job · step 에서 찾습니다.

```bash
gh run list --workflow ci-build-promote-publish.yml --limit 5
gh run view <run-id> --log-failed
```

---

## 8. 실제 적용 과정 (todo-lab9 → todo-lab-config)

이 워크플로를 `cstpeace0191/todo-lab9` 에 처음 적용하면서 진행한 순서와 결과입니다. 본인 계정으로 할 때는 `cstpeace0191`을 본인 ID 로 바꿉니다.

> 이 절은 당시 저장소 이름(`todo-lab-config`) 기준의 **진행 기록**입니다. 이후 Config 저장소는 `todo-lab-config_kustomize` / `todo-lab-config_helm` 으로 나뉘었습니다 (9절).

### 8.1 Config 저장소 만들기

`Lab4_GitOps/config-repo` 내용으로 Config 저장소 `todo-lab-config` 를 만듭니다.

```bash
cd 9thLecture
mkdir todo-lab-config && cp -r 09주차_실습자료/Lab4_GitOps/config-repo/. todo-lab-config/
cd todo-lab-config && find . -name "*.pdf" -delete

# 저장소 이름이 바뀌었으므로 Argo CD 매니페스트의 repoURL 등도 함께 바꾼다
grep -rl "todo-app-config" . | xargs sed -i 's/todo-app-config/todo-lab-config/g'

git init -b main && git add -A && git commit -m "init: Config 저장소"
gh repo create cstpeace0191/todo-lab-config --private --source . --remote origin --push
```

- 이름을 바꾸는 곳: `argocd/applicationset.yaml` · `argocd/root-app.yaml` 의 `repoURL`, `argocd/project.yaml` 의 `sourceRepos`, `argocd/notifications-cm.yaml` 의 경로, `README.md`. 빠뜨리면 Argo CD 가 옛 저장소를 찾습니다.
- **private** 로 만들었습니다. Argo CD 에는 자격 증명과 함께 등록합니다 (`argocd repo add … --username`). 공개로 바꾸려면:
  `gh repo edit cstpeace0191/todo-lab-config --visibility public --accept-visibility-change-consequences`
- 이미지 이름은 `base/deployment.yaml` · `overlays/{dev,stg,prod}/kustomization.yaml` 모두 `ghcr.io/cstpeace0191/todo-lab` 로, 워크플로의 `env.IMAGE` 와 같아야 합니다.

### 8.2 워크플로가 새 Config 저장소를 가리키게 하기

```yaml
env:
  IMAGE: ghcr.io/cstpeace0191/todo-lab
  CONFIG_REPO: cstpeace0191/todo-lab-config
```

### 8.3 Secret `CONFIG_REPO_TOKEN` 만들기

`GITHUB_TOKEN` 은 자기 저장소(todo-lab9)에만 권한이 있어 Config 저장소에 push · PR 을 할 수 없습니다. 그래서 **Config 저장소 하나에만** 쓰기 권한이 있는 Fine-grained PAT 를 만들어 Secret 으로 등록합니다.

**① PAT 발급** — https://github.com/settings/personal-access-tokens/new (웹 UI 에서만 발급 가능)

| 항목 | 값 |
|---|---|
| Token name | `todo-lab9-promote` |
| Expiration | 90 days |
| Repository access | **Only select repositories** → `todo-lab-config` 하나만 |
| Permissions → Repository | **Contents: Read and write**, **Pull requests: Read and write** (Metadata: Read 는 자동) |

**Generate token** 후 `github_pat_…` 값을 복사합니다 (다시 볼 수 없음).

**② todo-lab9 에 Secret 등록**

```bash
gh secret set CONFIG_REPO_TOKEN -R cstpeace0191/todo-lab9   # 프롬프트에 토큰 붙여넣기
gh secret list -R cstpeace0191/todo-lab9                    # CONFIG_REPO_TOKEN 확인
```

또는 웹: todo-lab9 → **Settings → Secrets and variables → Actions → New repository secret**.

- `gh secret set … -b github_pat_…` 처럼 명령에 토큰을 직접 쓰면 셸 히스토리에 남으므로 프롬프트로 붙여넣습니다.
- `gh auth token` 의 개인 토큰(모든 저장소 쓰기 권한)을 Secret 으로 넣지 않습니다 — 최소 권한 원칙 (Lab 3).
- 만료(90일)되면 promote 가 `Bad credentials` 로 실패합니다. 재발급 후 같은 명령으로 덮어씁니다.

### 8.4 첫 push 에서 만난 문제 — docker · publish · promote 가 모두 skipped

첫 push(`58d77a0`)에서는 backend · client 는 성공했는데 **이미지가 게시되지 않았습니다.**

```
✓ backend (3.13)  ✓ backend (3.14)  ✓ client
- check-inputs  - docker  - publish  - promote     ← 모두 skipped
```

- **원인**: docker job 에 `if:`가 없어 기본 조건 `success()`가 적용됐습니다. `success()`는 `needs` 체인 **위쪽 전체**를 보므로, push 에서 원래 건너뛰는 `check-inputs`의 `skipped`가 docker → publish → promote 로 전파됐습니다.
- **더 큰 문제**: 필수 검사 `docker`가 `skipped`(=통과 취급)가 되어, 빌드 · 스모크 테스트 없이도 PR 을 머지할 수 있는 상태였습니다.
- **수정** (4.3 · 4.4 절에 반영): 직접 의존하는 job 의 결과를 명시적으로 확인합니다.
  ```yaml
  docker:
    if: ${{ !cancelled() && needs.backend.result == 'success' && needs.client.result == 'success' }}
  publish:
    if: ${{ !cancelled() && needs.docker.result == 'success' && github.event_name != 'pull_request' }}
  ```

### 8.5 첫 성공 (push `605d8b8`, run 46375308188) — 이름 변경 전

이때는 이미지가 `ghcr.io/cstpeace0191/todo-app-fastapi`, Config 저장소가 `todo-app-fastapi-config` 였습니다.

| job | 결과 |
|---|---|
| check-inputs | skipped (push 이므로 정상) |
| backend (3.13) · backend (3.14) · client | ✅ success |
| docker | ✅ success — 빌드 1회 + 스모크 테스트 |
| publish | ✅ success — `ghcr.io/cstpeace0191/todo-app-fastapi:605d8b8…` · `:main` |
| promote | ✅ success — 승격 PR #1 `promote(dev): todo-app 605d8b8` 생성 |

PR #1 은 이름 변경 후 옛 이미지 이름을 가리키게 되어 **머지하지 않고 닫았습니다.**

### 8.6 이름 변경 — `todo-app-fastapi` → `todo-lab`

이미지를 `ghcr.io/cstpeace0191/todo-lab`, Config 저장소를 `todo-lab-config` 로 바꿨습니다 (커밋 `4d6a641`).

- **App 저장소**: 워크플로 `env.IMAGE` · `env.CONFIG_REPO`, `compose-prod-GitHub.yml`, 이 문서.
- **Config 저장소**: `gh repo rename todo-lab-config` 후, `base/deployment.yaml` · `overlays/*/kustomization.yaml` 의 이미지 이름. 저장소 이름을 바꾸면 GitHub 가 옛 주소를 리다이렉트하지만, 워크플로 · Argo CD 설정은 새 이름으로 고칩니다.
- **PAT**: Fine-grained PAT 는 저장소 ID 로 연결되므로 저장소 이름을 바꿔도 다시 만들 필요가 없습니다.

### 8.7 이름 변경 후 publish 실패 — `permission_denied: write_package`

`todo-lab` 패키지는 **이전 실습 저장소(`todo-lab-old`)에서 이미 만들어져** 그 저장소에 연결되어 있었습니다. 다른 저장소의 `GITHUB_TOKEN` 은 기본적으로 이 패키지에 쓸 수 없습니다.

```
denied: permission_denied: write_package
```

| 시도 | 조치 | 결과 |
|---|---|---|
| 1 | — | ❌ publish 실패 (promote 는 건너뜀) |
| 2 | 패키지 설정 → **Manage Actions access** → `todo-lab9` 추가 (Role: **Read**) | ❌ 같은 오류 — Read 로는 push 불가 |
| 3 | Role 을 **Write** 로 변경 | ✅ 성공 |

- 경로: https://github.com/users/cstpeace0191/packages/container/package/todo-lab → **Package settings → Manage Actions access → Add Repository**. 웹 UI 에서만 바꿀 수 있습니다.
- 재실행은 실패한 job 만: `gh run rerun <run-id> -R cstpeace0191/todo-lab9 --failed`. docker job 이 넘긴 이미지 파일(artifact)을 그대로 쓰므로 다시 빌드하지 않습니다.
- 패키지를 새로 만드는 경우(처음 push)에는 push 한 저장소에 자동으로 연결되어 이 설정이 필요 없습니다.

### 8.8 최종 결과 (push `4d6a641`, run 46377294091 attempt 3)

| job | 결과 |
|---|---|
| check-inputs | skipped (push 이므로 정상) |
| backend (3.13) · backend (3.14) · client · docker | ✅ success (attempt 1) |
| publish | ✅ success — `ghcr.io/cstpeace0191/todo-lab:4d6a641…` · `:main` |
| promote | ✅ success — Config 저장소에 승격 PR 생성 |

- **패키지**: https://github.com/users/cstpeace0191/packages/container/package/todo-lab (visibility: **public**)
- **승격 PR**: `todo-lab-config` #2 `promote(dev): todo-app 4d6a641` (브랜치 `promote/dev-4d6a641`)
  ```diff
   images:
     - name: ghcr.io/cstpeace0191/todo-lab
  -    newTag: main
  +    newTag: 4d6a64171854c0eb053b898d91b2bd388e606cb1
  ```
- 이 PR 을 머지하면 Argo CD 가 `todo-dev` 를 이 이미지로 동기화합니다 (Argo CD 에 `todo-lab-config` 가 자격 증명과 함께 등록되어 있어야 함). 이후 stg · prod 는 5장 순서대로 **같은 SHA** 로 수동 승격합니다.

```bash
# 확인 명령
gh run list -R cstpeace0191/todo-lab9 --workflow ci-build-promote-publish.yml -L 3
gh api user/packages/container/todo-lab --jq .visibility
gh pr list -R cstpeace0191/todo-lab-config --state all
```

---

## 9. Config 저장소 전환 (Kustomize ↔ Helm) 과 승격 단계 변경

### 9.1 배경

| 저장소 | 구조 | 이미지 태그 위치 | 공개 여부 |
|---|---|---|---|
| `cstpeace0191/todo-lab-config_kustomize` | `base/` + `overlays/<env>` | `overlays/<env>/kustomization.yaml` 의 `images[].newTag` | Public |
| `cstpeace0191/todo-lab-config_helm` | `charts/todo-app` + `envs/<env>` | `envs/<env>/values.yaml` 의 `image.tag` | Public |

- 기존 `todo-lab-config` 는 GitHub 에서 `todo-lab-config_kustomize` 로 이름이 바뀌었고, 옛 주소는 리다이렉트됩니다. 워크플로 · Argo CD 설정은 새 이름으로 고칩니다.
- 두 저장소는 이미지 이름(`ghcr.io/cstpeace0191/todo-lab`)과 승격 방식(태그 한 줄 PR)이 같고, **태그가 들어 있는 파일만 다릅니다.**

### 9.2 `CONFIG_REPO` 로 저장소 선택

```yaml
env:
  #CONFIG_REPO: cstpeace0191/todo-lab-config_kustomize
  CONFIG_REPO: cstpeace0191/todo-lab-config_helm
```

둘 중 **하나만** 활성화합니다. 바꿀 곳은 이 한 줄뿐이고, 승격 단계가 저장소 구조를 스스로 판별합니다.

### 9.3 `Update image tag` 단계

예전에는 이 단계가 Kustomize 전용(`overlays/<env>/kustomization.yaml` 고정)이라, `CONFIG_REPO` 를 helm 저장소로 바꾸면 **파일을 찾지 못해 promote 가 실패**했습니다. 지금은 아래처럼 판별합니다.

| Config 저장소에 있는 파일 | 동작 | 사전 검사 |
|---|---|---|
| `envs/<env>/values.yaml` | `yq -i '.image.tag = strenv(IMAGE_TAG)'` | `charts/todo-app/values.yaml` 의 `image.repository` == `env.IMAGE` |
| `overlays/<env>/kustomization.yaml` | `images[].newTag` 를 SHA 로 | `images[].name == IMAGE` 인 항목이 정확히 1개 |
| 둘 다 없음 | 오류로 종료 | — |

판별 순서는 Helm 파일 → Kustomize 파일 순입니다. 마지막에 바뀐 파일 내용을 `cat` 으로 출력해, 실행 로그에서 어떤 값이 들어갔는지 확인할 수 있습니다.

### 9.4 승격 PR 본문과 "이전 단계 앱 정리" Hook

승격 PR 본문에 다음 안내가 들어갑니다.

> 머지 후 todo-`<env>` 를 Sync 하면 Argo CD 가 동기화하고, PostSync Hook 이 이전 단계 앱(stg 는 dev, prod 는 dev · stg)을 삭제합니다.

이 동작은 이 워크플로가 아니라 **Config 저장소의 PostSync Hook** 이 합니다 (워크플로는 클러스터에 접근하지 않습니다).

| Sync 하는 앱 | 성공(Healthy) 후 삭제되는 앱 |
|---|---|
| `todo-dev` | 없음 |
| `todo-stg` | `todo-dev` |
| `todo-prod` | `todo-dev`, `todo-stg` (살아 있는 것만) |

- 새 환경이 Healthy 가 된 **뒤에만** 지우므로, prod 가 뜨기 전에 stg 가 사라지는 공백이 없습니다.
- dev 승격은 지울 이전 단계가 없으므로 아무것도 삭제하지 않습니다. 그래서 stg 승격 뒤 dev 가 지워져도 다음 main push 의 dev 승격 PR 이 계속 생깁니다. 다만 삭제된 앱을 다시 띄우려면 클러스터의 ApplicationSet 을 복원(`kubectl apply -f argocd/applicationset.yaml`)해야 합니다.
- 자세한 구조 · 권한 · 적용 순서 · 주의점은 각 저장소 문서를 봅니다: Kustomize → `todo-lab-config_kustomize.md` 9절, Helm → `todo-lab-config_helm.md` 5절.

### 9.5 저장소를 바꿀 때 확인할 것

| 항목 | 내용 |
|---|---|
| **`CONFIG_REPO_TOKEN` 의 대상 저장소** | Fine-grained PAT 는 저장소를 **직접 선택**합니다 (Only select repositories). 저장소 이름을 바꿔도 연결은 유지되지만, 다른 저장소(`_kustomize` ↔ `_helm`)로 바꾸면 PAT 설정에 그 저장소를 추가해야 합니다. 빠지면 promote 의 체크아웃이 `Repository not found` 로 실패합니다. |
| **이미지 이름** | `env.IMAGE` 와 Config 저장소의 이미지 이름(Kustomize `images[].name` / Helm `image.repository`)이 같아야 합니다. 9.3 의 사전 검사가 불일치를 잡아 줍니다. |
| **Argo CD 설정** | Config 저장소의 `argocd/applicationset.yaml` · `project.yaml` 의 저장소 주소도 같은 저장소를 가리켜야 합니다. 두 저장소의 ApplicationSet 은 이름(`todo`)이 같아서 **동시에 적용하지 않습니다**. |
| **중복 승격 PR** | 저장소를 바꿔도 같은 SHA 로 재실행하면 브랜치만 갱신하고 PR 을 중복으로 만들지 않는 동작은 같습니다. |

### 9.6 검증한 내용

수정한 `Update image tag` 단계를 워크플로에서 그대로 추출해, 두 저장소의 현재 `main` 내용으로 로컬에서 실행했습니다.

| 시나리오 | 결과 |
|---|---|
| Helm 저장소 × dev · stg · prod | 모두 종료 코드 0, `envs/<env>/values.yaml` 의 `image.tag` 가 새 SHA 로 변경 |
| Kustomize 저장소 × dev · stg · prod | 모두 종료 코드 0, `overlays/<env>/kustomization.yaml` 의 `newTag` 가 새 SHA 로 변경 |
| Helm 저장소 + 다른 이미지 이름 | `image.repository(…) 와 env.IMAGE(…) 가 다릅니다` 로 실패 |
| 어느 구조도 아닌 저장소 | "둘 다 없습니다" 로 실패 |

GitHub Actions 에서 실제 실행한 결과는 이 문서에 반영하지 않았습니다. 변경을 push 한 뒤 `workflow_dispatch` 로 한 번 실행해 확인하세요.

```bash
gh workflow run ci-build-promote-publish.yml --ref main -f target_env=dev
gh run list --workflow ci-build-promote-publish.yml --limit 3
gh run view <run-id> --log        # "Update image tag" 단계의 출력 확인
```


### 9.7 `CONFIG_REPO` 를 바꾸면 클러스터의 앱도 전환된다

`env.CONFIG_REPO` 는 승격 PR 의 대상일 뿐 아니라 **Argo CD 가 읽는 스위치** 이기도 합니다. `argocd/config-switch.yaml`(클러스터에 1회 설치)의 ApplicationSet 이 이 워크플로 파일을 git files generator 로 읽어, 활성 저장소의 `argocd/` 폴더를 `todo-config` 앱으로 배포합니다.

| `CONFIG_REPO` | 클러스터 |
|---|---|
| `…_helm` | `todo-helm-dev`(자동 Sync) · `todo-helm-stg` · `todo-helm-prod` 존재, `todo-kustomize-*` 는 삭제 |
| `…_kustomize` | `todo-kustomize-dev`(자동 Sync) · `todo-kustomize-stg` · `todo-kustomize-prod` 존재, `todo-helm-*` 는 삭제 |

- 이 워크플로는 **클러스터에 접근하지 않습니다.** push 한 파일을 Argo CD 가 Pull 해서(최대 1~4분) 전환합니다.
- Argo CD 가 읽는 것은 **GitHub Actions 가 도는 `cstpeace0191/todo-lab9` 의 `main`** 입니다. 소스를 받아 온 `getting-started-todo-app-fastapi_mod` 로 push 한 변경에는 Actions · 전환기가 반응하지 않습니다.
- **두 줄 중 하나만 활성화**하세요. 둘 다 켜면 YAML 키가 중복되어 Argo CD 가 값을 읽지 못해 전환되지 않습니다. 파일 이름을 바꾸거나 문법을 깨뜨려도 마찬가지입니다.
- 전환하면 비활성 저장소의 **prod 도 삭제**됩니다 (서비스 중단 · 외부 IP 해제 · 데이터 유실).
- 구조 · 설치 순서 · 타임라인 · 주의점은 `ArgoCD-workflow.md` 6절을 봅니다.
