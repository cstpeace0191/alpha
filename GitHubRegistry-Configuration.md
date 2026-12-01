# GitHub 저장소 생성 · GitHub Packages(ghcr.io) 공개 설정

이 프로젝트의 App 저장소와 이미지 경로는 다음과 같습니다.

| 항목 | 값 |
|---|---|
| GitHub 계정 | `cstpeace0191` |
| App 저장소 | `cstpeace0191/todo-lab9` (Public) |
| Config 저장소 | `cstpeace0191/todo-lab-config` (Private) |
| 컨테이너 이미지 (패키지) | `ghcr.io/cstpeace0191/todo-lab` (Public, `todo-lab9` 에 연결됨) |

> ghcr 경로의 계정 부분(`cstpeace0191`)은 **실제로 존재하는 GitHub 사용자 · 조직 이름**이어야 합니다.
> 없는 이름이면 push 가 `error from registry: not_found: owner not found` 로 실패합니다.

---

## 1. GitHub 저장소 생성

### 1-1. gh CLI

```bash
gh auth login                    # 최초 1회 (GitHub.com → HTTPS → 브라우저 인증)
gh auth status                   # 로그인 계정 확인
```

**(A) 빈 저장소를 만들고 clone**

```bash
gh repo create cstpeace0191/todo-lab9 --public --description "Todo app (FastAPI + React) CI/CD lab" --clone
cd todo-lab9
```

**(B) 이미 있는 로컬 폴더를 새 저장소로 올리기** — 가장 많이 쓰는 방법입니다.

```bash
cd todo-lab9
git init -b main                 # 이미 git 저장소면 생략
git add . && git commit -m "first commit"
gh repo create cstpeace0191/todo-lab9 --public --source=. --remote=origin --push
```

**(C) Config 저장소처럼 Private 으로**

```bash
gh repo create cstpeace0191/todo-lab-config --private --description "GitOps config for todo-lab"
```

| 옵션 | 의미 |
|---|---|
| `--public` · `--private` · `--internal` | 공개 범위 (`--internal` 은 조직 전용) |
| `--source=.` | 현재 폴더를 저장소 내용으로 사용 |
| `--remote=origin` | 로컬에 추가할 remote 이름 |
| `--push` | 만든 뒤 현재 브랜치를 바로 push |
| `--clone` | 만든 빈 저장소를 현재 위치에 clone |
| `--add-readme` · `--gitignore Python` · `--license mit` | 초기 파일 생성 (빈 저장소를 만들 때만) |

확인 · 변경:

```bash
gh repo view cstpeace0191/todo-lab9 --web                                          # 브라우저로 열기
gh repo view cstpeace0191/todo-lab9 --json visibility -q .visibility               # PUBLIC / PRIVATE
gh repo edit cstpeace0191/todo-lab9 --visibility public --accept-visibility-change-consequences
```

### 1-2. GitHub 웹 (GUI)

1. github.com 오른쪽 위 **+** → **New repository**
2. **Owner**: `cstpeace0191` · **Repository name**: `todo-lab9`
3. **Description** (선택)
4. **Public** 또는 **Private** 선택
5. 로컬에 이미 코드가 있으면 **Add a README · .gitignore · license 를 모두 체크하지 않습니다** (체크하면 첫 push 가 충돌)
6. **Create repository**
7. 안내 화면의 "…or push an existing repository from the command line" 명령을 로컬에서 실행

```bash
git remote add origin https://github.com/cstpeace0191/todo-lab9.git
git branch -M main
git push -u origin main
```

공개 범위 변경: 저장소 → **Settings** → **General** 맨 아래 **Danger Zone** → **Change repository visibility**.

### 1-3. CI/CD 를 위한 저장소 설정

저장소를 만든 뒤 Settings → Secrets and variables → Actions 에 다음을 넣습니다 (자세한 설명은 상위 폴더 `README.md` 의 "CI/CD 를 위한 GitHub · GCP 설정").

```bash
gh secret set CONFIG_REPO_TOKEN -R cstpeace0191/todo-lab9          # 프롬프트에 Fine-grained PAT 붙여넣기
gh variable set GCP_WIF_PROVIDER    -R cstpeace0191/todo-lab9 -b "projects/<프로젝트 번호>/locations/global/workloadIdentityPools/github/providers/github"
gh variable set GCP_SERVICE_ACCOUNT -R cstpeace0191/todo-lab9 -b "gha-publisher@ssu-agent-vertex-12345.iam.gserviceaccount.com"
```

---

## 2. GitHub Packages(ghcr.io) 를 Public 으로 공개하기

워크플로가 `GITHUB_TOKEN` 으로 `ghcr.io/cstpeace0191/todo-lab` 에 처음 push 하면 **패키지가 생기고, 기본은 Private** 입니다.
Private 패키지는 로그인 없이 받을 수 없어 kind · GKE 에서 `ImagePullBackOff` (`unauthorized` / `denied`) 가 납니다.
Public 으로 바꾸면 누구나 인증 없이 `docker pull` 할 수 있고, 클러스터에 `imagePullSecrets`(`ghcr-secret`) 가 필요 없습니다.

> 현재 `todo-lab` 패키지는 이미 Public 입니다.

> **되돌릴 수 없음**: GitHub 에서는 패키지를 **한 번 Public 으로 바꾸면 다시 Private 으로 바꿀 수 없습니다**. 다시 비공개가 필요하면 패키지를 삭제하고 새로 push 해야 합니다.

### 2-1. GitHub 웹 (GUI) — 공개 범위는 웹에서만 바꿀 수 있음

GitHub REST API · `gh` CLI 에는 패키지 공개 범위를 바꾸는 명령이 없습니다. 웹에서 바꿉니다.

1. `https://github.com/cstpeace0191?tab=packages` (프로필 → **Packages** 탭) → `todo-lab` 클릭
   - 또는 저장소 `todo-lab9` 메인 화면 오른쪽 **Packages** → `todo-lab`
2. 오른쪽 아래 **Package settings**
3. 맨 아래 **Danger Zone** → **Change visibility**
4. **Public** 선택 → 확인란에 패키지 이름 `todo-lab` 입력 → **I understand the consequences, change package visibility**

같은 **Package settings** 화면에서:

- **Manage Actions access**: 다른 저장소의 워크플로가 이 패키지에 push/pull 하려면 여기에 저장소를 추가하고 역할(Read · Write · Admin)을 줍니다.
- **Inherit access from source repository**: 연결된 저장소(`todo-lab9`)의 권한을 그대로 따르게 합니다.

### 2-2. gh CLI 로 확인

바꾸기는 웹에서만 가능하지만, 상태 확인은 CLI 로 할 수 있습니다.

```bash
# 내 컨테이너 패키지 목록과 공개 범위
gh api "users/cstpeace0191/packages?package_type=container" --jq '.[] | "\(.name)\t\(.visibility)"'

# todo-lab 패키지 하나
gh api users/cstpeace0191/packages/container/todo-lab --jq '"\(.name) \(.visibility) repo=\(.repository.full_name)"'

# 인증 없이 받아지는지 확인
docker logout ghcr.io
docker pull ghcr.io/cstpeace0191/todo-lab:main
```

`gh api` 로 패키지를 조회하려면 토큰에 `read:packages` 권한이 필요합니다. 없으면 `gh auth refresh -s read:packages` 를 실행합니다.

### 2-3. 패키지와 저장소 연결

패키지가 저장소에 연결되어 있으면 저장소 화면의 **Packages** 에 표시되고, 저장소 권한을 상속할 수 있습니다.
`GITHUB_TOKEN` 으로 Actions 에서 push 한 패키지는 보통 자동으로 연결됩니다. 연결되지 않았다면 Dockerfile 에 다음 라벨을 넣고 다시 push 합니다.

```dockerfile
LABEL org.opencontainers.image.source=https://github.com/cstpeace0191/todo-lab9
```

또는 Package settings → **Connect repository** 에서 연결합니다.

### 2-4. Private 으로 유지할 때 (imagePullSecrets)

공개하지 않으려면 클러스터에 ghcr 로그인 정보를 Secret 으로 넣습니다. `read:packages` 권한의 PAT(classic) 가 필요합니다.

```bash
kubectl create secret docker-registry ghcr-secret \
  --docker-server=ghcr.io \
  --docker-username=cstpeace0191 \
  --docker-password=<read:packages 권한 PAT>
```

그리고 Deployment 의 Pod 템플릿에 추가합니다 (`kind-deployment-GitHub.yaml` · `GKE-deployment-GitHub.yaml` 의 주석 해제).

```yaml
      imagePullSecrets:
        - name: ghcr-secret
```

---

## 3. 주의

- Public 패키지 · 저장소의 이미지는 **누구나 받아 내용을 볼 수 있습니다**. 이미지 안에 `.env` · `ANTHROPIC_API_KEY` · 비밀번호를 넣지 않습니다.
- 저장소가 Public 이어도 패키지는 별도로 Private 일 수 있습니다. 둘의 공개 범위는 **따로** 확인합니다.
- Public 패키지의 저장 공간과 다운로드 트래픽은 무료입니다. Private 패키지는 계정 플랜의 무료 한도를 넘으면 과금됩니다.

| 증상 | 원인 · 조치 |
|---|---|
| push `owner not found` | ghcr 경로의 계정 이름이 실제 GitHub 사용자가 아님 |
| push `denied: installation not allowed to Write organization package` · `permission_denied` | 워크플로 `permissions: packages: write` 누락, 또는 Package settings → Manage Actions access 에 저장소가 없음 |
| pull `unauthorized` · `denied` (kind · GKE `ImagePullBackOff`) | 패키지가 Private → 2-1 로 Public 전환, 또는 2-4 의 `ghcr-secret` 사용 |
| `gh api .../packages` 가 403 | 토큰에 `read:packages` 없음 → `gh auth refresh -s read:packages` |
| 저장소 Packages 에 이미지가 안 보임 | 패키지가 저장소와 연결 안 됨 → 2-3 |
