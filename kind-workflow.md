# kind 설치 · 클러스터 생성 · Argo CD 설치 (Windows)

Windows PC 에 kind(Kubernetes IN Docker)로 로컬 쿠버네티스 클러스터 `my-k8s` 를 만들고, 그 위에 Argo CD 를 설치하는 순서입니다.
명령은 **PowerShell** 기준이며, bash 와 다른 부분은 따로 적었습니다.

| 항목 | 값 |
|---|---|
| 클러스터 이름 | `my-k8s` |
| kubectl 컨텍스트 | `kind-my-k8s` (kind 가 `kind-<클러스터 이름>` 으로 자동 생성) |
| 구성 파일 | `kind-config-2workers.yaml` — control-plane 1 + worker 2 |
| 호스트 포트 | `80` · `443` (Ingress) · `30080` (NodePort) → control-plane 노드 |
| Argo CD | `v3.6.1` (Lab4 와 같은 버전), 네임스페이스 `argocd` |

---

## 1. 설치 (winget)

kind 는 노드를 Docker 컨테이너로 띄우므로 **Docker Desktop 이 먼저** 있어야 합니다.

```powershell
winget install -e --id Docker.DockerDesktop      # Docker Desktop (WSL 2 백엔드) — 설치 후 재부팅 · 실행
winget install -e --id Kubernetes.kind           # kind
winget install -e --id Kubernetes.kubectl        # kubectl
winget install -e --id argoproj.argocd           # Argo CD CLI (선택 — UI 만 쓸 거면 생략 가능)
```

- winget 이 설치한 명령은 **새 터미널을 열어야** PATH 에 잡힙니다 (VS Code 는 창을 다시 열기).
- Docker Desktop 은 처음 실행할 때 WSL 2 설치 · 활성화를 요구할 수 있습니다. 작업 표시줄의 고래 아이콘이 **Running** 이 될 때까지 기다립니다.
- 이미 설치되어 있으면 `winget upgrade -e --id Kubernetes.kind` 처럼 업그레이드합니다.

설치 확인:

```powershell
docker version            # Client · Server 가 모두 나와야 함 (Server 가 없으면 Docker Desktop 미실행)
kind version
kubectl version --client
argocd version --client
```

---

## 2. kind 클러스터 생성 (`kind-config-2workers.yaml`)

`todo-lab9` 폴더에서 실행합니다.

```powershell
cd todo-lab9
kind create cluster --name my-k8s --config kind-config-2workers.yaml
```

`kind-config-2workers.yaml` 이 만드는 구성:

| 노드 | 역할 | 비고 |
|---|---|---|
| `my-k8s-control-plane` | control-plane | 라벨 `ingress-ready=true`, 호스트 `80` · `443` · `30080` 포트 연결 |
| `my-k8s-worker` | worker | |
| `my-k8s-worker2` | worker | |

- 80/443 은 Ingress 컨트롤러용, 30080 은 `kind-service-np.yaml` 의 NodePort 를 `localhost:30080` 으로 노출하기 위한 것입니다.
- **포트 충돌**: 이 포트를 다른 프로그램이 쓰고 있으면 생성이 실패합니다 (`address already in use`). 개발용 `docker compose up` 의 Traefik 등이 흔한 원인이므로 먼저 `docker compose down` 합니다.
  사용 중인 프로그램 확인: `netstat -ano | findstr ":80 "` → 마지막 열의 PID 를 `tasklist /fi "pid eq <PID>"` 로 확인.

생성 확인:

```powershell
kind get clusters                    # my-k8s
kubectl config current-context       # kind-my-k8s
kubectl get nodes -o wide            # 노드 3개 Ready (1~2분 걸릴 수 있음)
kubectl cluster-info --context kind-my-k8s
```

GKE 등 다른 클러스터 컨텍스트도 함께 있다면, `kubectl apply` 전에 현재 컨텍스트를 꼭 확인합니다.

```powershell
kubectl config get-contexts
kubectl config use-context kind-my-k8s
```

### 삭제 · 다시 만들기

```powershell
kind delete cluster --name my-k8s
kind create cluster --name my-k8s --config kind-config-2workers.yaml
```

- `kind delete cluster` 는 노드 컨테이너와 kubeconfig 의 `kind-my-k8s` 항목을 함께 지웁니다.
- 새 클러스터는 빈 상태입니다. `kind load docker-image` 로 넣은 이미지, Secret(`gar-secret` 등), Ingress 컨트롤러, Argo CD 를 **다시 설치**해야 합니다.
- Docker Desktop 을 재시작하면 kind 노드 컨테이너도 다시 시작되며, 보통 클러스터는 그대로 유지됩니다.

---

## 3. Argo CD 설치

### 3-1. 설치

Argo CD 의 CRD 가 커서 일반 `kubectl apply` 는 `metadata.annotations: Too long` 오류가 납니다. **`--server-side`** 로 적용합니다.

```powershell
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.1/manifests/install.yaml
```

설치 확인 (모든 Pod 가 `Running` 이 될 때까지 1~3분):

```powershell
kubectl get pods -n argocd -w
kubectl get crd applications.argoproj.io applicationsets.argoproj.io appprojects.argoproj.io
```

| Pod | 역할 |
|---|---|
| `argocd-server` | API · 웹 UI |
| `argocd-repo-server` | Git 저장소를 받아 매니페스트 렌더링 (kustomize · helm) |
| `argocd-application-controller` | 원하는 상태(Git) 와 실제 상태(클러스터) 비교 · 동기화 |
| `argocd-applicationset-controller` | ApplicationSet 으로 Application 여러 개 생성 |
| `argocd-dex-server` | SSO 연동 |
| `argocd-redis` | 캐시 |
| `argocd-notifications-controller` | 알림 (Slack · webhook 등) |

### 3-2. 웹 UI 접속

**1) 초기 admin 비밀번호**

```powershell
argocd admin initial-password -n argocd
```

CLI 가 없으면 Secret 에서 직접 꺼냅니다.

```powershell
# PowerShell
$p = kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}"
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p))
```

```bash
# bash (Git Bash)
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo
```

**2) port-forward** — 별도 터미널에서 계속 실행해 둡니다 (닫으면 접속 끊김).

```powershell
kubectl port-forward svc/argocd-server -n argocd 8080:443
```

브라우저에서 `https://localhost:8080` → 인증서 경고는 **고급 → 계속 진행** → 사용자 `admin` / 위 비밀번호.

**3) CLI 로그인 · 비밀번호 변경**

```powershell
argocd login localhost:8080 --username admin --insecure
argocd account update-password
kubectl -n argocd delete secret argocd-initial-admin-secret     # 변경 후 초기 비밀번호 Secret 삭제 (권장)
```

### 3-3. Config 저장소 연결 · 앱 등록

Config 저장소 `cstpeace0191/todo-lab-config` 는 **Private** 이므로 Argo CD 에 읽기 권한을 등록해야 합니다.
`todo-lab-config` 에 Contents: Read 권한이 있는 Fine-grained PAT 를 씁니다 (`--password` 를 빼면 프롬프트에서 입력).

```powershell
argocd repo add https://github.com/cstpeace0191/todo-lab-config.git --username cstpeace0191
argocd repo list                                   # STATUS: Successful
```

AppProject · ApplicationSet 을 적용하면 `overlays/{dev,stg,prod}` 가 네임스페이스 `todo-dev` · `todo-stg` · `todo-prod` 에 배포됩니다.
`todo-lab-config` 저장소를 clone 한 폴더에서 실행합니다.

```powershell
kubectl apply -f argocd/project.yaml -f argocd/applicationset.yaml
argocd app list                                    # todo-dev · todo-stg · todo-prod
kubectl get pods -n todo-dev
```

(또는 `argocd/root-app.yaml` 하나만 적용하면 App of Apps 방식으로 `argocd/` 폴더 전체를 Argo CD 가 관리합니다.)

### 3-4. 이미지 pull 확인

kind 노드는 GCP · GitHub 로그인 정보가 없으므로 이미지 저장소가 **Public** 이어야 인증 없이 받을 수 있습니다.

- ghcr `ghcr.io/cstpeace0191/todo-lab` · GAR `suntaechung-repo` 는 현재 Public 입니다.
- Private 으로 바꾸면 각 네임스페이스에 pull secret 이 필요합니다 → `GitHubRegistry-Configuration.md` 2-4, `GKE-workflow.md` 4-1 참고.

### 3-5. Argo CD 제거

```powershell
kubectl delete -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.1/manifests/install.yaml
kubectl delete namespace argocd
```

클러스터째 지울 때는 `kind delete cluster --name my-k8s` 만으로 충분합니다.

---

## 4. 문제 해결

| 증상 | 원인 · 조치 |
|---|---|
| `kind` · `kubectl` · `argocd` 명령을 찾을 수 없음 | winget 설치 후 터미널을 새로 열지 않음 → 새 PowerShell · VS Code 창 |
| `Cannot connect to the Docker daemon` · `docker version` 에 Server 없음 | Docker Desktop 미실행 → 실행 후 Running 상태 확인 |
| `kind create cluster` 중 `address already in use` · `port is already allocated` | 80/443/30080 사용 중 → `docker compose down` 또는 해당 프로그램 종료 |
| `node(s) already exist for a cluster with the name "my-k8s"` | 같은 이름 클러스터가 있음 → `kind delete cluster --name my-k8s` 후 다시 생성 |
| `kubectl` 이 `connection refused` · 엉뚱한 클러스터 응답 | 컨텍스트가 다름, 또는 클러스터가 지워졌는데 컨텍스트만 남음 → `kubectl config use-context kind-my-k8s`, `kind get clusters` 확인 |
| Argo CD 설치 중 `metadata.annotations: Too long` | `--server-side` 누락 → 3-1 명령으로 다시 적용 |
| `https://localhost:8080` 접속 안 됨 | port-forward 터미널이 닫힘 → 다시 실행 |
| `argocd login` 이 `x509` 인증서 오류 | `--insecure` 누락 |
| `argocd repo add` 실패 · 앱이 `ComparisonError: authentication required` | Private 저장소 PAT 누락 · 만료 · 권한 부족 → PAT 재발급 후 `argocd repo add ... --upsert` |
| Pod `ImagePullBackOff` | 이미지 저장소가 Private 이거나 태그 없음 → 3-4 |
