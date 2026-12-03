# build-and-publish 워크플로 동작 설명

대상 파일: [build-and-publish.yml](build-and-publish.yml)

## 1. 한눈에 보기

`main` 브랜치에 push 되면 GitHub Actions가 다음 일을 순서대로 수행합니다.

```
push to main
   │
   ▼
[러너 VM 생성: ubuntu-latest]
   │ 1. 소스 체크아웃
   │ 2. 이미지 이름 소문자 변환
   │ 3. Docker Buildx 준비
   │ 4. ghcr.io 로그인
   │ 5. 이미지 빌드 + 푸시  (태그 = 커밋 SHA)
   │ 6. 출처 증명(SLSA provenance) 생성·서명·게시
   ▼
ghcr.io/<소유자>/<저장소>:<커밋SHA>  +  서명된 attestation
```

## 2. 트리거와 권한

```yaml
on:
  push:
    branches: [main]
```
- `main` 브랜치로 push(PR 머지 포함)될 때만 실행됩니다. PR 단계에서는 실행되지 않으므로, 레지스트리에는 검토를 통과해 머지된 코드만 게시됩니다.

```yaml
permissions:
  contents: read      # 워크플로 전체 기본값
```
- 워크플로 전체의 `GITHUB_TOKEN` 기본 권한을 **읽기 전용**으로 제한합니다(최소 권한 원칙).

```yaml
jobs:
  image:
    permissions:
      contents: read
      packages: write       # ghcr.io에 이미지 푸시
      id-token: write       # OIDC 토큰 발급 (서명용)
      attestations: write   # 출처 증명을 GitHub에 저장
```
- `image` 잡에만 필요한 권한을 추가로 부여합니다. 다른 잡이 생기더라도 이 권한을 물려받지 않습니다.
- `id-token: write`는 비밀키를 저장하지 않고도 "이 GitHub 워크플로가 만든 것"임을 증명하는 **OIDC 토큰**을 받기 위해 필요합니다.

## 3. 잡 실행 환경

- `runs-on: ubuntu-latest` : GitHub이 잡마다 새 Ubuntu 가상머신을 띄우고, 잡이 끝나면 폐기합니다. Docker가 기본 설치되어 있습니다.
- `timeout-minutes: 30` : 빌드가 멈추거나 무한 대기해도 30분 후 강제 종료하여 비용 낭비를 막습니다.

## 4. 단계별 상세 동작

### 4-1. `actions/checkout@v4`
- 저장소 코드를 러너의 작업 디렉터리로 내려받습니다(push를 일으킨 커밋 기준).
- `persist-credentials: false` : 토큰을 `.git/config`에 남기지 않습니다. 이후 단계(빌드 컨텍스트에 포함된 스크립트 등)가 토큰을 읽어 가는 것을 방지합니다.

### 4-2. 이미지 이름 만들기 (`id: image`)
```bash
echo "name=ghcr.io/${REPO,,}" >> "$GITHUB_OUTPUT"
```
- ghcr.io는 **소문자 이름만** 허용합니다. 그런데 `github.repository`(예: `CstPeace/MyRepo`)에는 대문자가 있을 수 있어 bash의 `${변수,,}`(소문자 변환)를 사용합니다.
- 결과(`name=ghcr.io/cstpeace/myrepo`)를 `$GITHUB_OUTPUT`에 기록하면 이후 단계에서 `${{ steps.image.outputs.name }}`으로 참조할 수 있습니다.
- **`REPO`는 어디에 정의되나?** 같은 스텝의 `env:` 블록(yml 22~23행)에서 정의됩니다.
  ```yaml
  - id: image
    run: echo "name=ghcr.io/${REPO,,}" >> "$GITHUB_OUTPUT"
    env:
      REPO: ${{ github.repository }}   # ← 여기서 REPO 정의
  ```
  - 워크플로 실행 시 GitHub이 `${{ github.repository }}`를 `소유자/저장소` 문자열(예: `cstpeace0191/todo-lab9`)로 치환하고, 그 값을 이 스텝의 셸 프로세스에 **환경변수 `REPO`** 로 넘깁니다.
  - 따라서 `run:` 안의 `${REPO,,}`는 GitHub Actions 표현식(`${{ }}`)이 아니라 **bash 변수 확장**입니다. `env:`는 해당 스텝에서만 유효하며 다른 스텝에서는 `REPO`를 쓸 수 없습니다.
  - `github.repository`는 `github` 컨텍스트가 기본 제공하는 값이라 별도 정의 없이 쓸 수 있습니다.

#### `REPO: ${{ github.repository }}` 한 줄 해부

| 구성 요소 | 의미 |
|---|---|
| `env:` | 이 스텝 안에서만 유효한 환경변수를 선언하는 블록 |
| `REPO` (콜론 앞) | 만들 환경변수의 **이름**. 임의로 정한 이름이며 `NAME`처럼 바꿔도 됩니다(`run:`의 `${REPO,,}`도 함께 변경). |
| `${{ ... }}` | **GitHub Actions 표현식** 문법. 셸이 실행되기 *전에* GitHub 서버/러너가 먼저 평가하여 값으로 치환합니다. |
| `github.repository` | 표현식 안에서 `github` 컨텍스트의 `repository` 속성을 읽는 것 |

실행 시 치환 과정:
```
REPO: ${{ github.repository }}
        │  (표현식 평가, 셸 실행 전)
        ▼
REPO: cstpeace0191/todo-lab9          → 스텝의 환경변수 REPO="cstpeace0191/todo-lab9"
        │  (bash 실행)
        ▼
${REPO,,}  →  cstpeace0191/todo-lab9  (소문자 변환)
```

#### `github.repository` 란?
- **`github` 컨텍스트**: 워크플로 실행에 대한 정보(저장소, 커밋, 실행자, 이벤트 등)를 담고 있는 객체로, GitHub이 자동으로 채워 줍니다. 사용자가 정의하지 않아도 어느 스텝에서든 `${{ github.* }}`로 읽을 수 있습니다.
- **`github.repository`**: 워크플로가 실행 중인 저장소의 `소유자/저장소이름` 문자열입니다. 대소문자는 저장소 생성 시 표기를 그대로 따릅니다(예: `cstpeace0191/todo-lab9`). 이 때문에 ghcr.io용 이름을 만들려면 소문자 변환이 필요합니다.
- 이 파일에서 쓰이는 같은 계열의 값들:

| 표현식 | 값 예시 | 사용 위치 |
|---|---|---|
| `github.repository` | `cstpeace0191/todo-lab9` | 이미지 이름 생성 (`REPO`) |
| `github.actor` | `cstpeace0191` | ghcr.io 로그인 사용자명 |
| `github.sha` | `48ae018...`(40자 커밋 해시) | 이미지 태그 |
| `secrets.GITHUB_TOKEN` | (마스킹됨) | ghcr.io 로그인 비밀번호 |
| `steps.<id>.outputs.<키>` | `ghcr.io/cstpeace0191/todo-lab9` | 이전 스텝 결과 참조 |

> 참고: `github.repository`, `github.actor`, `github.sha`는 `github` 컨텍스트의 값이고, `secrets.*`와 `steps.*`는 각각 별개의 컨텍스트입니다. 위 표의 예시 값은 설명용이며 실제 값은 실행 때 결정됩니다.

#### 예시: `cstpeace0191` 계정의 `todo-lab9` 저장소에서 실행되면?

**네, 자동으로 채워집니다.** 이 워크플로가 `cstpeace0191/todo-lab9` 저장소에서 실행되면 사용자가 아무것도 정의하지 않아도 GitHub이 실행 시점에 컨텍스트를 채웁니다.

```
github.repository = cstpeace0191/todo-lab9
```

이 값은 "워크플로 파일이 실제로 실행되는 저장소"의 `소유자/저장소이름`입니다. yml 파일에 저장소 이름을 적어 두지 않아도 되므로, **같은 워크플로 파일을 다른 저장소로 복사해도 수정 없이** 그 저장소 기준으로 동작합니다.

이 경우 각 단계의 값은 다음과 같이 정해집니다.

| 단계 | 결과 |
|---|---|
| `env: REPO` | `cstpeace0191/todo-lab9` |
| `${REPO,,}` (소문자 변환) | `cstpeace0191/todo-lab9` (이미 소문자라 변화 없음) |
| 이미지 이름 (`steps.image.outputs.name`) | `ghcr.io/cstpeace0191/todo-lab9` |
| 최종 이미지 태그 | `ghcr.io/cstpeace0191/todo-lab9:<커밋 SHA 40자>` |
| `github.actor` | push한 사용자 (본인이 push했다면 `cstpeace0191`) |

주의할 점:
- `github.repository`의 소유자 부분은 **저장소 소유자**입니다. 개인 계정 저장소면 계정 이름, 조직 저장소면 조직 이름(예: `my-org/todo-lab9`)이 됩니다.
- **포크**한 저장소에서 실행되면 원본이 아니라 포크한 계정 기준(`포크한계정/todo-lab9`)으로 채워집니다.
- `github.actor`는 저장소 소유자와 같지 않을 수 있습니다. 협업자가 push하면 그 협업자의 계정 이름이 들어갑니다. 반면 `github.repository`는 누가 push하든 저장소 기준으로 같은 값입니다.
- 대문자가 섞인 저장소 이름(예: `CstPeace0191/Todo-Lab9`)이라면 `${REPO,,}` 덕분에 이미지 이름만 소문자(`ghcr.io/cstpeace0191/todo-lab9`)로 바뀝니다.
- 확인 방법: Actions 실행 로그에서 해당 스텝을 열면 `env:` 아래에 `REPO: cstpeace0191/todo-lab9`처럼 치환된 값이 출력됩니다.

#### 왜 `${{ github.repository }}`를 `run:`에 직접 쓰지 않고 `env:`로 넘기나?
`github.repository`를 `run:` 안에 `${{ }}`로 직접 넣지 않고 `env:`로 넘기는 이유: 표현식이 셸 스크립트에 문자열로 치환되면 **스크립트 인젝션** 위험이 있기 때문입니다. 환경변수로 전달하면 단순 값으로만 취급됩니다.

### 4-3. `docker/setup-buildx-action@v3`
- Docker Buildx(BuildKit 기반 빌더)를 설정합니다. 다음 단계의 `build-push-action`이 이 빌더를 사용합니다.

### 4-4. `docker/login-action@v3`
- `ghcr.io`(GitHub Container Registry)에 로그인합니다.
- 사용자명은 `github.actor`(워크플로를 일으킨 사용자), 비밀번호는 자동 발급되는 `secrets.GITHUB_TOKEN`입니다. 별도의 PAT를 저장할 필요가 없으며, 이 토큰은 잡이 끝나면 만료됩니다.
- 이 토큰에 `packages: write`가 있어야 푸시가 성공합니다(2번 항목).

### 4-5. `docker/build-push-action@v6` (`id: push`)
- `context: .` : 저장소 루트를 빌드 컨텍스트로 삼아 루트의 `Dockerfile`로 이미지를 빌드합니다.
- `push: true` : 빌드 후 레지스트리로 푸시합니다.
- `tags: <이름>:${{ github.sha }}` : 태그를 **커밋 SHA**로 지정합니다. `latest` 같은 가변 태그와 달리 어떤 커밋에서 만든 이미지인지 추적 가능하고, 덮어써지지 않습니다. 이는 이후 GitOps(Lab4)에서 배포 버전을 정확히 지정하는 데 쓰입니다.
- 푸시가 끝나면 이미지의 **digest**(`sha256:...`, 이미지 내용의 해시)가 `steps.push.outputs.digest`로 출력됩니다.

### 4-6. `actions/attest-build-provenance@v2`
빌드된 이미지에 대한 **출처 증명(provenance)** 을 만듭니다.

1. 이미지 이름(`subject-name`)과 digest(`subject-digest`)를 "증명 대상"으로 지정합니다.
2. 워크플로 정보(저장소, 커밋, 워크플로 파일, 러너 등)를 담은 SLSA provenance 문서(in-toto 형식)를 생성합니다.
3. `id-token: write`로 받은 OIDC 토큰을 Sigstore에 제시하고, 단기 인증서를 발급받아 문서에 **서명**합니다(장기 비밀키 불필요, keyless 서명).
4. 서명 기록은 Sigstore 투명성 로그에 남고, `attestations: write` 권한으로 GitHub 저장소의 attestation 목록에도 저장됩니다.
5. `push-to-registry: true` 이므로 증명이 이미지와 같은 ghcr.io 레지스트리에도 함께 게시됩니다.

이후 누구나 다음처럼 "이 이미지가 정말 이 저장소의 워크플로에서 빌드되었는가"를 검증할 수 있습니다.
```bash
gh attestation verify oci://ghcr.io/<소유자>/<저장소>:<SHA> -R <소유자>/<저장소>
```

### 4-7. `steps:` 블록 전체 코드 상세 해설

```yaml
steps:
  - uses: actions/checkout@v4
    with:
      persist-credentials: false
  - id: image           # ghcr.io는 소문자 이름만 허용
    run: echo "name=ghcr.io/${REPO,,}" >> "$GITHUB_OUTPUT"
    env:
      REPO: ${{ github.repository }}
  - uses: docker/setup-buildx-action@v3
  - uses: docker/login-action@v3
    with:
      registry: ghcr.io
      username: ${{ github.actor }}
      password: ${{ secrets.GITHUB_TOKEN }}
  - id: push
    uses: docker/build-push-action@v6
    with:
      context: .
      push: true
      tags: ${{ steps.image.outputs.name }}:${{ github.sha }}
  - uses: actions/attest-build-provenance@v2
    with:
      subject-name: ${{ steps.image.outputs.name }}
      subject-digest: ${{ steps.push.outputs.digest }}
      push-to-registry: true
```

#### (1) `steps:` 와 각 키의 의미

- `steps:`는 한 잡 안에서 **위에서 아래로 순서대로** 실행되는 작업 목록입니다. 모든 스텝은 **같은 러너 VM**에서 실행되므로 디스크(작업 디렉터리, `~/.docker` 등)를 공유합니다.
- 어느 한 스텝이 실패하면 기본적으로 **뒤의 스텝은 실행되지 않고** 잡이 실패 처리됩니다(`if: always()` 등을 따로 지정하지 않은 경우).
- 이 파일에서 쓰는 스텝 키는 다음과 같습니다.

| 키 | 의미 |
|---|---|
| `uses:` | 미리 만들어진 **액션**(재사용 가능한 작업 단위)을 실행합니다. `소유자/저장소@버전` 형식이며, 액션 코드는 해당 GitHub 저장소에서 가져옵니다. |
| `with:` | `uses:`로 부른 액션에 넘기는 **입력값(인자)**. 어떤 이름을 받는지는 액션마다 다릅니다. |
| `run:` | 러너의 셸(ubuntu에서는 bash)에서 직접 실행할 **명령어**. |
| `env:` | 그 스텝에서만 유효한 **환경변수**. |
| `id:` | 스텝에 붙이는 **이름표**. 뒤 스텝에서 `steps.<id>.outputs.<키>`로 이 스텝의 결과를 참조할 때 필요합니다. |

- `actions/checkout@v4`처럼 `@v4`는 액션의 버전(태그)입니다. 태그는 나중에 가리키는 코드가 바뀔 수 있으므로, 보안을 더 엄격히 하려면 커밋 SHA로 고정하기도 합니다. 이 실습 파일은 편의상 메이저 버전 태그를 사용합니다.

#### (2) 스텝별 줄 단위 해설

**스텝 1 — 소스 내려받기**
```yaml
- uses: actions/checkout@v4
  with:
    persist-credentials: false
```
| 줄 | 설명 |
|---|---|
| `uses: actions/checkout@v4` | 저장소 코드를 러너의 작업 디렉터리로 가져옵니다. 이 스텝이 없으면 러너는 빈 디렉터리라서 뒤의 `docker build`가 `Dockerfile`과 소스를 찾지 못합니다. |
| `persist-credentials: false` | 기본값(`true`)이면 인증 토큰이 `.git/config`에 남아 이후 스텝이 읽을 수 있습니다. `false`로 두면 토큰을 남기지 않습니다. 이 잡은 코드를 더 push할 일이 없으므로 불필요한 노출을 막는 설정입니다. |

**스텝 2 — 이미지 이름 계산**
```yaml
- id: image           # ghcr.io는 소문자 이름만 허용
  run: echo "name=ghcr.io/${REPO,,}" >> "$GITHUB_OUTPUT"
  env:
    REPO: ${{ github.repository }}
```
| 줄 | 설명 |
|---|---|
| `id: image` | 이 스텝의 이름표. 뒤에서 `steps.image.outputs.name`으로 결과를 꺼내 씁니다. |
| `run: echo "name=ghcr.io/${REPO,,}" >> "$GITHUB_OUTPUT"` | `${REPO,,}`는 bash의 전부 소문자 변환입니다. `name=값` 형태의 한 줄을 `$GITHUB_OUTPUT`(러너가 스텝마다 제공하는 임시 파일)에 추가하면, 러너가 이를 읽어 `steps.image.outputs.name`으로 등록합니다. 화면에 `echo`만 하는 것이 아니라 **다음 스텝으로 값을 전달하는 통로**에 쓰는 것이 핵심입니다. |
| `env: REPO: ${{ github.repository }}` | 실행 전에 `github.repository`가 `cstpeace0191/todo-lab9`로 치환되어 환경변수 `REPO`가 됩니다(4-2 항목 참고). |

결과: `steps.image.outputs.name` = `ghcr.io/cstpeace0191/todo-lab9`

**스텝 3 — 빌더 준비**
```yaml
- uses: docker/setup-buildx-action@v3
```
- 입력값 없이 기본 설정으로 Docker Buildx 빌더를 만듭니다. 다음 스텝의 `build-push-action`은 이 빌더(BuildKit)를 이용해 이미지를 빌드합니다.

**스텝 4 — 레지스트리 로그인**
```yaml
- uses: docker/login-action@v3
  with:
    registry: ghcr.io
    username: ${{ github.actor }}
    password: ${{ secrets.GITHUB_TOKEN }}
```
| 줄 | 설명 |
|---|---|
| `registry: ghcr.io` | 로그인할 레지스트리 주소. 생략하면 Docker Hub로 로그인합니다. |
| `username: ${{ github.actor }}` | 워크플로를 일으킨 사용자 이름. |
| `password: ${{ secrets.GITHUB_TOKEN }}` | GitHub이 실행마다 자동 발급하는 임시 토큰. 저장소 Secrets에 미리 등록하지 않아도 사용할 수 있고, 잡이 끝나면 만료됩니다. 쓰기 권한은 잡 수준 `permissions`의 `packages: write`로 결정됩니다. |

- 로그인 정보는 러너의 Docker 설정 파일(`~/.docker/config.json`)에 저장되고, 다음 스텝의 빌드·푸시가 이를 사용합니다. 액션은 잡이 끝날 때 자동으로 로그아웃합니다.

**스텝 5 — 이미지 빌드 및 푸시**
```yaml
- id: push
  uses: docker/build-push-action@v6
  with:
    context: .
    push: true
    tags: ${{ steps.image.outputs.name }}:${{ github.sha }}
```
| 줄 | 설명 |
|---|---|
| `id: push` | 이 스텝의 출력(`digest`)을 뒤에서 `steps.push.outputs.digest`로 참조하기 위한 이름표. |
| `context: .` | 빌드 컨텍스트(Dockerfile이 `COPY`할 수 있는 파일 범위)를 저장소 루트로 지정. `Dockerfile`은 별도 지정이 없으면 컨텍스트 안의 `Dockerfile`을 사용합니다. |
| `push: true` | 빌드 후 레지스트리로 푸시. 생략하면 빌드만 하고 러너 안에만 남아 사라집니다. |
| `tags:` | 이름과 태그. 스텝 2의 출력과 커밋 SHA를 이어 붙여 `ghcr.io/cstpeace0191/todo-lab9:<40자 SHA>`가 됩니다. |

- 출력 `digest`: 푸시된 이미지 매니페스트의 `sha256:...` 해시. 태그는 나중에 다른 이미지를 가리키도록 바꿀 수 있지만 digest는 내용 자체의 해시라서 변하지 않습니다. 그래서 다음 스텝의 증명 대상으로 digest를 씁니다.

**스텝 6 — 출처 증명 생성**
```yaml
- uses: actions/attest-build-provenance@v2
  with:
    subject-name: ${{ steps.image.outputs.name }}
    subject-digest: ${{ steps.push.outputs.digest }}
    push-to-registry: true
```
| 줄 | 설명 |
|---|---|
| `subject-name` | 증명 대상 이미지의 이름. **태그를 붙이지 않은** 이름(`ghcr.io/cstpeace0191/todo-lab9`)이어야 하므로 스텝 2의 출력을 그대로 씁니다. 스텝 5의 `tags` 값(`:SHA` 포함)을 쓰면 안 됩니다. |
| `subject-digest` | 증명 대상의 정확한 내용 해시. 스텝 5가 출력한 digest를 사용합니다. |
| `push-to-registry: true` | 증명을 GitHub뿐 아니라 이미지가 있는 레지스트리에도 저장합니다. |

#### (3) 스텝 사이의 데이터 흐름

스텝은 서로 변수를 직접 공유하지 못합니다. 각 `run:`은 새 셸 프로세스이므로 한 스텝의 `env:`나 셸 변수는 다음 스텝에서 보이지 않습니다. 대신 **outputs**를 통해 전달합니다.

```
[스텝2 id: image]  echo "name=..." >> $GITHUB_OUTPUT
        │  steps.image.outputs.name = ghcr.io/cstpeace0191/todo-lab9
        ├───────────────▶ [스텝5 id: push]   tags: <name>:<github.sha>
        │                        │  steps.push.outputs.digest = sha256:...
        └───────────────▶ [스텝6 attest]  subject-name = <name>
                                 ▲        subject-digest = <digest>
                                 └────────────── 스텝5의 digest
```

| 전달되는 값 | 만든 스텝 | 쓰는 스텝 |
|---|---|---|
| `steps.image.outputs.name` | 스텝 2 | 스텝 5(`tags`), 스텝 6(`subject-name`) |
| `steps.push.outputs.digest` | 스텝 5 | 스텝 6(`subject-digest`) |
| 레지스트리 로그인 상태 | 스텝 4 | 스텝 5(푸시), 스텝 6(증명 푸시) |
| 체크아웃된 소스 | 스텝 1 | 스텝 5(빌드 컨텍스트) |

러너의 디스크는 스텝끼리 공유되므로 로그인 정보와 소스 파일은 outputs 없이도 이어지고, 값(문자열)은 outputs로 넘기는 것이 구분 기준입니다.

#### (4) 순서가 중요한 이유
- 스텝 1(체크아웃) 전에 빌드하면 소스가 없습니다.
- 스텝 2(이름 계산)와 스텝 5(푸시) 사이의 순서가 바뀌면 `steps.image.outputs.name`이 비어 있습니다.
- 스텝 4(로그인) 전에 푸시하면 인증 오류로 실패합니다.
- 스텝 5(푸시)가 끝나야 digest가 생기므로 스텝 6(증명)은 반드시 그 뒤에 와야 합니다.

## 5. 실행 결과: 무엇이 어디에 저장되나?

`cstpeace0191/todo-lab9`에서 실행된 경우를 기준으로 정리합니다.

### 5-1. 저장 위치 한눈에 보기

| 무엇 | 어디에 | 얼마나 유지되나 |
|---|---|---|
| 컨테이너 이미지(레이어 + 매니페스트) | **ghcr.io** `ghcr.io/cstpeace0191/todo-lab9:<커밋 SHA>` | 직접 삭제할 때까지 |
| 출처 증명(provenance) 사본 | **ghcr.io** (이미지와 같은 패키지 안, `push-to-registry: true` 효과) | 직접 삭제할 때까지 |
| 출처 증명 기록 | **GitHub 저장소의 Attestations** (`github.com/cstpeace0191/todo-lab9/attestations`) | 저장소가 있는 동안 |
| 서명 인증서·서명 기록 | **Sigstore 투명성 로그**(공개 저장소는 공개 로그) | 영구(삭제 불가) |
| 실행 로그 | **저장소 Actions 탭** → 해당 실행(run) | 기본 90일 |
| 소스 코드·빌드 컨텍스트·이미지 레이어 캐시 | 러너 VM의 디스크 | **잡 종료와 함께 폐기** |
| 스텝 출력(`$GITHUB_OUTPUT`), `GITHUB_TOKEN`, OIDC 토큰 | 러너 메모리/임시 파일 | 잡 종료 시 소멸(토큰은 만료) |

### 5-2. 항목별 설명

**① ghcr.io (GitHub Container Registry) — 이미지**
- 이미지 이름은 `ghcr.io/cstpeace0191/todo-lab9`, 태그는 푸시한 커밋의 SHA입니다. push마다 새 태그가 쌓이며 서로 덮어쓰지 않습니다.
- 내용은 레이어와 매니페스트(이미지 구성 정보)이고, 매니페스트의 해시가 **digest**(`sha256:...`)입니다. 이후 증명은 이 digest에 묶입니다.
- GitHub 화면에서는 계정 프로필의 **Packages** 탭(또는 연결된 저장소 화면)에서 볼 수 있습니다. 새로 만들어진 패키지는 보통 **비공개**로 시작하며, 공개 여부는 패키지 설정에서 바꿀 수 있습니다.
- 저장소에 연결되어 보이게 하려면 이미지에 `org.opencontainers.image.source` 라벨이 필요합니다. 이 워크플로는 라벨을 따로 지정하지 않으므로 저장소 화면에 자동 연결되지 않을 수 있습니다.

**② ghcr.io — 증명 사본**
- `push-to-registry: true`이므로 서명된 provenance가 이미지와 같은 레지스트리에 별도 항목(OCI 아티팩트)으로 함께 저장됩니다. 그래서 이미지를 받는 쪽이 레지스트리만으로도 증명을 찾아 검증할 수 있습니다.

**③ GitHub Attestations — 증명 기록**
- `attestations: write` 권한으로 저장소의 Attestations 목록에 등록됩니다. 어떤 워크플로·커밋·러너가 어떤 digest를 만들었는지 확인할 수 있고, `gh attestation verify`가 이 정보를 사용합니다.
- 비공개 저장소의 attestation은 GitHub Enterprise Cloud 플랜이 필요합니다. 무료 계정의 비공개 저장소에서는 이 스텝이 실패할 수 있습니다.

**④ Sigstore 투명성 로그 — 서명 기록**
- 서명에 쓴 단기 인증서와 서명 사실이 공개 투명성 로그에 남습니다. 누구나 조회할 수 있고 사후에 지울 수 없어, 기록 조작을 막는 역할을 합니다.
- 공개 저장소의 서명 기록은 공개 Sigstore 로그에 올라가므로, 저장소 이름과 워크플로 경로가 외부에 노출됩니다. 비공개 저장소는 GitHub이 운영하는 별도 Sigstore 인스턴스를 사용합니다.

**⑤ Actions 탭 — 실행 로그**
- 각 스텝의 출력(치환된 `env:` 값, 빌드 로그, 푸시된 digest 등)이 저장되며, 기본 보존 기간은 90일입니다.

### 5-3. 저장되지 않는 것
- **저장소 코드는 바뀌지 않습니다.** 이 워크플로는 `contents: read`뿐이라 커밋·태그를 만들지 않습니다.
- **빌드 캐시는 남지 않습니다.** 캐시 설정(`cache-from`/`cache-to`)이 없고 러너는 매번 새 VM이므로, 실행할 때마다 처음부터 빌드합니다.
- **배포는 일어나지 않습니다.** 이미지를 레지스트리에 올리는 데까지만 수행하며, 실제 배포는 이후 단계(Lab4 GitOps 등)에서 이 이미지를 가져가 처리합니다.

## 6. 최종 결과물

| 산출물 | 위치 | 의미 |
|---|---|---|
| 컨테이너 이미지 | `ghcr.io/<소유자>/<저장소>:<커밋 SHA>` | 배포 대상 |
| 서명된 provenance | GitHub attestations + ghcr.io | 공급망 보안(누가·어디서·어떻게 빌드했는지 증명) |

## 7. 참고: 이 워크플로의 보안 설계 포인트

- 최소 권한: 기본 `contents: read`, 필요한 잡에서만 쓰기 권한 부여
- `persist-credentials: false`로 토큰 잔류 방지
- `env:`를 통한 값 전달로 스크립트 인젝션 방지
- 불변 태그(커밋 SHA) + digest 기반 증명으로 변조 탐지 가능
- 장기 비밀키 없이 OIDC로 서명(keyless)
- 참고로 이 워크플로에는 테스트/린트가 없고 레이어 캐시 설정도 없습니다. 테스트·린트는 별도의 CI 워크플로(Lab2)에서 수행하며, 캐시를 추가하면 빌드 시간을 줄일 수 있습니다.
