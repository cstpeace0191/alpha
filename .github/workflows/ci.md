# GitHub Actions CI 워크플로 설명 (`ci.yml`)

이 문서는 `.github/workflows/ci.yml`의 구조와 각 설정·단계의 역할을 정리한 문서입니다.

---

## 1. 전체 실행 흐름

PR이 생성·갱신되거나 `main` 브랜치에 push되면 **백엔드 검사(`backend`)**와 **프론트엔드 검사(`client`)**가 병렬로 실행되고, 두 작업이 모두 통과하면 **Docker 운영 이미지 빌드 및 스모크 테스트(`docker`)**가 실행됩니다.

```mermaid
flowchart LR
    T["Trigger: PR / push(main) / 수동 실행"]
    T --> B1["backend (3.13)"]
    T --> B2["backend (3.14)"]
    T --> C["client"]
    B1 --> D["docker (final 빌드 + 스모크 테스트)"]
    B2 --> D
    C --> D
```

---

## 2. 워크플로 전역 설정

### `name` / `on` (트리거)
```yaml
name: CI
on:
  pull_request:
  push:
    branches: [main]
  workflow_dispatch:
```
- `pull_request`: 모든 PR 생성·업데이트 시 자동 실행
- `push` (`branches: [main]`): `main` 브랜치에 병합·푸시될 때 실행
- `workflow_dispatch`: GitHub Actions 탭에서 수동 실행 허용
- **`paths` 필터를 사용하지 않는 이유**: 브랜치 보호 규칙의 필수 검사(Required Status Checks)가 설정되어 있을 때 `paths` 필터로 워크플로가 건너뛰어지면, PR이 영원히 대기(`Expected — Waiting for status to be reported`) 상태에 빠지기 때문입니다.

### `permissions` (권한)
```yaml
permissions:
  contents: read
```
- `GITHUB_TOKEN`의 권한을 저장소 읽기(`contents: read`)로만 제한합니다.
- Lab 3 보안 하드닝 단계에서는 최상위 권한을 `permissions: {}`로 비우고 job 단위로 최소 권한을 부여하는 방식으로 강화합니다.

### `concurrency` (동시성 제어)
```yaml
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
```
- 같은 브랜치/PR(`github.ref`)에 새 커밋이 연속으로 푸시되면, 이전 커밋에서 돌고 있던 실행을 자동 취소(`cancel-in-progress: true`)해 러너 자원과 대기 시간을 절약합니다.

---

## 3. Job 상세 설명

### 3.1 `backend` (`backend (3.13)`, `backend (3.14)`)
- **실행 환경**: `ubuntu-latest`, 제한 시간 `15분`, 기본 작업 디렉터리 `backend/`
- **매트릭스 전략 (`strategy.matrix`)**:
  - `python: ["3.13", "3.14"]` — 두 Python 버전에서 병렬로 검증합니다 (`Dockerfile`은 `3.14` 사용).
  - `fail-fast: false` — 한 버전이 실패해도 다른 버전의 결과를 끝까지 확인합니다.
- **실행 단계 (`steps`)**:
  1. **체크아웃 & Python 설정**: `actions/checkout@v7`, `actions/setup-python@v7` (`pip` 캐시 키는 `backend/requirements.txt` 기준)
  2. **의존성 설치**: `pip install -r requirements.txt`
  3. **정적 분석 (Lint)**: `ruff check . --output-format github`
     - 규칙과 파일별 예외는 `backend/pyproject.toml`의 `[tool.ruff]` 설정을 따릅니다.
     - `--output-format github` 옵션으로 PR Files Changed 화면에 경고/오류 주석을 바로 표시합니다.
  4. **테스트 및 커버리지 측정**:
     ```bash
     set -o pipefail
     python -m pytest --cov --cov-report=term-missing --cov-report=xml \
            --cov-fail-under=80 | tee pytest.txt
     ```
     - `set -o pipefail`: `pytest`가 실패했을 때 `| tee` 때문에 종료 코드가 `0`으로 묻히는 것을 방지합니다.
     - `--cov-fail-under=80`: 테스트 커버리지가 80% 미만이면 실패 처리합니다 (`[tool.coverage.run]`에서 `postgres.py` 제외).
  5. **Job 요약 출력 (`Write job summary`)**: `if: always()` 조건으로 테스트 성패와 무관하게 `pytest.txt`의 마지막 15줄을 GitHub Actions 요약(`$GITHUB_STEP_SUMMARY`)에 기록합니다.
  6. **커버리지 아티팩트 업로드 (`Upload coverage artifact`)**: `if: always()` 조건으로 `backend/coverage.xml`을 `coverage-3.13` / `coverage-3.14` 이름으로 저장합니다.

---

### 3.2 `client`
- **실행 환경**: `ubuntu-latest`, 제한 시간 `10분`, 기본 작업 디렉터리 `client/`
- **실행 단계 (`steps`)**:
  1. **체크아웃 & Node.js 설정**: `actions/checkout@v7`, `actions/setup-node@v7` (`node-version: "22"`, `Dockerfile`의 `node:22-slim`과 일치, `client/package-lock.json` 기준 `npm` 캐시)
  2. **의존성 설치**: `npm ci --ignore-scripts`
     - `package-lock.json`에 고정된 버전 그대로 설치하며, `--ignore-scripts`로 패키지의 `postinstall` 등 임의 스크립트 실행을 차단해 공급망 공격을 완화합니다.
  3. **코드 검사 및 빌드**:
     - `npm run lint` (ESLint)
     - `npm run typecheck` (`tsc -b` 타입 검사)
     - `npm run build` (`tsc -b && vite build && node copy-build.js`)

---

### 3.3 `docker`
- **의존성**: `needs: [backend, client]` — 백엔드(3.13 · 3.14)와 클라이언트 검사가 모두 성공한 경우에만 실행됩니다.
- **실행 환경**: `ubuntu-latest`, 제한 시간 `20분`
- **실행 단계 (`steps`)**:
  1. **체크아웃 & Buildx 설정**: `actions/checkout@v7`, `docker/setup-buildx-action@v4`
  2. **운영 이미지 빌드 (`Build final image`)**:
     - `docker/build-push-action@v7`로 `Dockerfile`의 `final` 타깃을 빌드합니다 (`push: false`, `load: true`, 태그 `todo-app:ci`).
     - `Dockerfile`의 `final` 스테이지가 `test` 스테이지(`pytest`)에 의존하므로, 컨테이너 내부 테스트까지 통과해야 이미지가 생성됩니다.
  3. **스모크 테스트 (`Smoke test`)**:
     - 빌드된 `todo-app:ci` 이미지를 3000번 포트로 기동한 뒤 최대 20초간 매초 `GET http://localhost:3000/api/greeting`을 호출합니다.
     - 200 응답을 받으면 즉시 성공(`exit 0`), 20초 내에 응답하지 않으면 `docker logs todo`를 출력하고 실패(`exit 1`)합니다.

---

## 4. 브랜치 보호(Branch Protection)와의 연동

이 워크플로가 생성하는 4개의 체크 이름은 `main` 브랜치 보호 규칙의 필수 검사(`required_status_checks.contexts`)로 등록해 사용합니다:

- `backend (3.13)`
- `backend (3.14)`
- `client`
- `docker`
