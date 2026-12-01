# GKE 클러스터 생성 · 배포 워크플로

GCP 프로젝트 `ssu-agent-vertex-12345` 에 worker 노드 2개짜리 GKE Standard 클러스터 `suntaechung-k8s-cluster` 를 만들고,
GCP Artifact Registry(GAR) 의 `todo-lab` 이미지를 배포하는 순서입니다.

| 항목 | 값 |
|---|---|
| 프로젝트 ID | `ssu-agent-vertex-12345` |
| 위치 | **영역(zone)** `asia-northeast3-a` (서울 리전 `asia-northeast3` 의 a 영역) |
| 클러스터 이름 | `suntaechung-k8s-cluster` |
| 모드 · 노드 | Standard · worker 노드 2개 (`e2-medium`: 2 vCPU · 4 GB) |
| 이미지 | `asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-lab:main` |
| kubectl 컨텍스트 | `gke_ssu-agent-vertex-12345_asia-northeast3-a_suntaechung-k8s-cluster` |

> **영역(zone) 과 리전(region)**: `asia-northeast3-a` 는 영역입니다. `--zone` 으로 만들면 `--num-nodes 2` 가 그대로 **노드 2개**가 됩니다.
> `--region asia-northeast3` 로 만들면 리전 안의 영역 3개에 **각각** 2개씩, 모두 6개가 생기므로 주의합니다.

---

## 1. 사전 준비 (최초 1회)

**1) gcloud 계정 · 프로젝트 확인**

```bash
gcloud auth login                                   # 프로젝트 권한이 있는 계정 (브라우저 인증)
gcloud config set project ssu-agent-vertex-12345
gcloud config list                                  # account · project 확인
```

**2) Kubernetes Engine API 켜기**

켜지 않으면 `Kubernetes Engine API has not been used in project ... or it is disabled` (403) 오류가 납니다. 켜는 데 1~2분 걸립니다.

```bash
gcloud services enable container.googleapis.com --project ssu-agent-vertex-12345
```

**3) kubectl · GKE 인증 플러그인**

kubectl 이 GKE 에 인증하려면 `gke-gcloud-auth-plugin` 이 필요합니다 (없으면 `executable gke-gcloud-auth-plugin not found`).

```bash
gcloud components install kubectl gke-gcloud-auth-plugin
gke-gcloud-auth-plugin --version
```

---

## 2. 클러스터 생성

```bash
gcloud container clusters create suntaechung-k8s-cluster \
  --project ssu-agent-vertex-12345 \
  --zone asia-northeast3-a \
  --num-nodes 2 \
  --machine-type e2-medium \
  --disk-size 30
```

PowerShell 에서는 줄바꿈 `\` 대신 한 줄로 씁니다.

```powershell
gcloud container clusters create suntaechung-k8s-cluster --project ssu-agent-vertex-12345 --zone asia-northeast3-a --num-nodes 2 --machine-type e2-medium --disk-size 30
```

| 옵션 | 의미 |
|---|---|
| `--zone asia-northeast3-a` | 단일 영역 클러스터. 컨트롤 플레인과 노드가 모두 이 영역에 생김 |
| `--num-nodes 2` | 기본 노드 풀(`default-pool`)의 worker 노드 수 |
| `--machine-type e2-medium` | 노드 사양. 이 앱(backend 2 + postgres 1)에 충분 |
| `--disk-size 30` | 노드 부팅 디스크 30 GB (기본 100 GB 보다 비용 절감) |

- 생성에 5분 안팎이 걸립니다. 끝나면 kubeconfig 에 컨텍스트가 자동 추가되고 **현재 컨텍스트로 전환**됩니다.
- 기본값으로 VPC-native 클러스터가 되며, Ingress 는 컨테이너 기반 부하 분산(NEG)을 씁니다.
- 노드는 프로젝트의 기본 Compute 서비스 계정(`<프로젝트 번호>-compute@developer.gserviceaccount.com`)으로 동작합니다.

---

## 3. kubectl 연결 확인

```bash
gcloud container clusters get-credentials suntaechung-k8s-cluster --zone asia-northeast3-a --project ssu-agent-vertex-12345
kubectl config current-context        # gke_ssu-agent-vertex-12345_asia-northeast3-a_suntaechung-k8s-cluster
kubectl get nodes                     # 노드 2개 Ready
```

- `get-credentials` 는 다른 PC 에서 쓰거나 kubeconfig 를 지운 뒤 다시 연결할 때 실행합니다.
- 같은 PC 에 kind(`kind-my-k8s`) 와 GKE 컨텍스트가 함께 있으므로, `kubectl apply` 전에 **반드시 현재 컨텍스트를 확인**합니다.

```bash
kubectl config use-context gke_ssu-agent-vertex-12345_asia-northeast3-a_suntaechung-k8s-cluster   # GKE 로
kubectl config use-context kind-my-k8s                                                           # kind 로
```

---

## 4. GAR 이미지 pull 권한

GKE 노드는 **같은 프로젝트의 GAR** 이미지를 노드 서비스 계정으로 인증해 받습니다. 그래서 kind 와 달리 `imagePullSecrets` 가 필요 없습니다.

| 환경 | GAR(Private) 이미지 인증 |
|---|---|
| kind (로컬) | 노드가 GCP 신원이 없음 → `gar-secret` (`imagePullSecrets`) 필요 |
| GKE (같은 프로젝트) | 노드 서비스 계정이 자동 인증 → 설정 불필요 |

노드 서비스 계정에 읽기 권한이 있는지 확인합니다 (`roles/editor` 또는 `roles/artifactregistry.reader` 가 있으면 됨).

```bash
PROJECT_NUMBER=$(gcloud projects describe ssu-agent-vertex-12345 --format='value(projectNumber)')
gcloud projects get-iam-policy ssu-agent-vertex-12345 \
  --flatten='bindings[].members' \
  --filter="bindings.members:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --format='value(bindings.role)'
```

권한이 없어 Pod 가 `ImagePullBackOff` (403) 이면 GAR 저장소에 읽기 권한을 줍니다.

```bash
gcloud artifacts repositories add-iam-policy-binding suntaechung-repo \
  --location asia-northeast3 --project ssu-agent-vertex-12345 \
  --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --role=roles/artifactregistry.reader
```

### 4-1. (선택) GAR 저장소를 Public 으로 공개하기

GAR 저장소는 기본이 **Private** 이라, GCP 신원이 없는 곳(kind · 다른 PC 의 `docker pull` · 다른 프로젝트)에서는 `403 Forbidden` 으로 받지 못합니다.
저장소에 **`allUsers` → `roles/artifactregistry.reader`** 를 주면 누구나 인증 없이 이미지를 받을 수 있습니다. 이 경우 kind 의 `gar-secret`(`imagePullSecrets`) 도 필요 없어집니다.

> 현재 `suntaechung-repo` 는 이미 공개 상태입니다 (`allUsers` 에 `artifactregistry.reader` 부여됨).

**gcloud CLI**

```bash
# 공개 (읽기만 허용 — push 는 여전히 gha-publisher 서비스 계정만 가능)
gcloud artifacts repositories add-iam-policy-binding suntaechung-repo \
  --location asia-northeast3 --project ssu-agent-vertex-12345 \
  --member=allUsers --role=roles/artifactregistry.reader

# 확인
gcloud artifacts repositories get-iam-policy suntaechung-repo \
  --location asia-northeast3 --project ssu-agent-vertex-12345

# 인증 없이 pull 되는지 확인 (docker logout 상태에서)
docker logout asia-northeast3-docker.pkg.dev
docker pull asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-lab:main

# 다시 Private 으로
gcloud artifacts repositories remove-iam-policy-binding suntaechung-repo \
  --location asia-northeast3 --project ssu-agent-vertex-12345 \
  --member=allUsers --role=roles/artifactregistry.reader
```

**GCP 콘솔 (GUI)**

1. 콘솔 → **Artifact Registry** → **저장소** → `suntaechung-repo` 선택 (위치 `asia-northeast3`)
2. 오른쪽 **권한** 패널 (안 보이면 상단 **정보 패널 표시**) → **주 구성원 추가**
3. 새 주 구성원: `allUsers` · 역할: **Artifact Registry 리더** (`Artifact Registry Reader`) → **저장**
4. "이 리소스를 공개적으로 액세스할 수 있도록 하시겠습니까?" 경고에서 **공개 액세스 허용**
5. 되돌리려면 같은 패널에서 `allUsers` 행의 휴지통 아이콘으로 삭제

**주의**

- 프로젝트 또는 조직에 **도메인 제한 공유** 정책(`constraints/iam.allowedPolicyMemberDomains`)이 걸려 있으면 `allUsers` 추가가 거부됩니다.
- 공개 저장소의 이미지는 **누구나 받아 내용을 볼 수 있습니다**. 이미지 안에 `.env` · API 키 · 비밀번호를 넣지 않습니다 (이 프로젝트는 Secret · ConfigMap 으로 런타임에 주입).
- 공개 저장소에서 다른 사람이 받아 가는 트래픽도 **네트워크 egress 비용**으로 프로젝트에 청구될 수 있습니다.
- `roles/artifactregistry.writer` 등 쓰기 역할은 절대 `allUsers` 에 주지 않습니다.

---

## 5. 앱 배포

```bash
kubectl apply -f GKE-deployment-GCP.yaml     # Secret · ConfigMap · PVC(standard-rwo) · postgres · todo-backend
kubectl get pods -w                          # postgres 1 + todo-backend 2 가 Running 이 될 때까지
```

외부 노출은 둘 중 하나를 고릅니다.

**(A) LoadBalancer 서비스** — 가장 간단합니다. 외부 IP 할당에 1~2분 걸립니다.

```bash
kubectl apply -f GKE-service-lb.yaml
kubectl get svc todo-backend-lb -w           # EXTERNAL-IP 가 <pending> → IP 로 바뀌면
curl http://<EXTERNAL-IP>/api/items
```

**(B) Ingress (외부 HTTP(S) 부하 분산기)** — NodePort 서비스를 백엔드로 씁니다. 부하 분산기 생성에 5분 이상 걸릴 수 있습니다.

```bash
kubectl apply -f GKE-service-np.yaml -f GKE-ingress.yaml
kubectl get ingress todo-backend-ingress -w  # ADDRESS 가 할당되면
curl -H "Host: www.ssu-cloud-computing-gke.com" http://<ADDRESS>/api/items
```

새 이미지가 GAR 에 push 된 뒤 다시 받으려면 (`imagePullPolicy: Always`):

```bash
kubectl rollout restart deployment/todo-backend
kubectl rollout status deployment/todo-backend
```

---

## 6. Argo CD 설치

GKE 클러스터에는 Argo CD 가 **기본으로 설치되어 있지 않습니다** (`argocd` 네임스페이스 · `applications.argoproj.io` CRD 없음).
Google 이 제공하는 관리형 GitOps 는 Config Sync 이고, Argo CD 는 직접 설치합니다. 설치 방법은 kind 와 같습니다 (Lab4 와 같은 `v3.6.1`).

설치되어 있는지 확인:

```bash
kubectl get ns argocd                       # NotFound 면 미설치
kubectl get crd | grep argoproj
```

### 6-1. 설치

먼저 GKE 컨텍스트인지 확인합니다.

```bash
kubectl config use-context gke_ssu-agent-vertex-12345_asia-northeast3-a_suntaechung-k8s-cluster
kubectl config current-context
```

CRD 가 커서 일반 `kubectl apply` 는 `metadata.annotations: Too long` 오류가 나므로 **`--server-side`** 로 적용합니다.

```bash
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.1/manifests/install.yaml

# 모든 Pod 가 Ready 가 될 때까지 대기 (GKE 에서 1분 안팎)
kubectl -n argocd wait --for=condition=Ready pods --all --timeout=300s
kubectl -n argocd get pods
kubectl get crd applications.argoproj.io applicationsets.argoproj.io appprojects.argoproj.io
```

정상이면 Pod 7개가 `Running` 입니다: `argocd-server` · `argocd-repo-server` · `argocd-application-controller-0` · `argocd-applicationset-controller` · `argocd-dex-server` · `argocd-redis` · `argocd-notifications-controller`.

### 6-2. 웹 UI 접속

**(A) port-forward** — 외부에 노출하지 않으므로 실습에 권장합니다. 별도 터미널에서 계속 실행해 둡니다.

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443
```

브라우저에서 `https://localhost:8080` → 인증서 경고는 **고급 → 계속 진행** → 사용자 `admin`.

**(B) LoadBalancer 로 외부 공개** — 공인 IP 가 생겨 인터넷에서 로그인 화면이 보이고, 부하 분산기 비용이 듭니다. 비밀번호를 반드시 바꾼 뒤 씁니다.

```bash
kubectl patch svc argocd-server -n argocd -p '{"spec":{"type":"LoadBalancer"}}'
kubectl get svc argocd-server -n argocd -w        # EXTERNAL-IP 할당 후 https://<EXTERNAL-IP>
# 되돌리기
kubectl patch svc argocd-server -n argocd -p '{"spec":{"type":"ClusterIP"}}'
```

PowerShell 에서는 JSON 따옴표를 이스케이프해야 합니다: `-p '{\"spec\":{\"type\":\"LoadBalancer\"}}'`.

**초기 admin 비밀번호 · 로그인 · 변경**

```bash
argocd admin initial-password -n argocd
# CLI 가 없으면
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo

argocd login localhost:8080 --username admin --insecure       # (B) 면 <EXTERNAL-IP>
argocd account update-password
kubectl -n argocd delete secret argocd-initial-admin-secret   # 변경 후 삭제 (권장)
```

PowerShell 에서 Secret 을 직접 꺼낼 때:

```powershell
$p = kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}"
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p))
```

`argocd login` 은 현재 kubectl 컨텍스트가 아니라 **접속 주소**로 서버를 구분합니다. kind 와 GKE 를 모두 port-forward 로 쓰면 둘 다 `localhost:8080` 이 되므로, 한쪽을 `8081:443` 처럼 다른 포트로 엽니다.

### 6-3. Config 저장소 연결 · 앱 등록

Private 저장소 `cstpeace0191/todo-lab-config` 를 Contents: Read 권한 Fine-grained PAT 로 등록합니다 (`--password` 를 빼면 프롬프트 입력).

```bash
argocd repo add https://github.com/cstpeace0191/todo-lab-config.git --username cstpeace0191
argocd repo list                                   # STATUS: Successful

# todo-lab-config 를 clone 한 폴더에서
kubectl apply -f argocd/project.yaml -f argocd/applicationset.yaml
argocd app list                                    # todo-dev · todo-stg · todo-prod
kubectl get pods -n todo-prod
```

GKE 노드는 같은 프로젝트의 GAR 이미지를 노드 서비스 계정으로 받고, ghcr `todo-lab` 은 Public 이므로 별도 pull secret 이 필요 없습니다.

### 6-4. 제거

```bash
kubectl delete -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.1/manifests/install.yaml
kubectl delete namespace argocd
```

(B) 로 LoadBalancer 를 만들었다면 이 삭제로 부하 분산기도 함께 지워집니다.

---

## 7. 운영 · 비용 관리

GKE Standard 는 **노드 VM · 디스크 · 부하 분산기 비용이 클러스터가 있는 동안 계속** 나옵니다.

```bash
# 노드를 0 개로 줄여 잠시 멈춤 (컨트롤 플레인 관리 수수료는 계속 발생할 수 있음)
gcloud container clusters resize suntaechung-k8s-cluster --node-pool default-pool --num-nodes 0 --zone asia-northeast3-a --project ssu-agent-vertex-12345

# 다시 2 개로
gcloud container clusters resize suntaechung-k8s-cluster --node-pool default-pool --num-nodes 2 --zone asia-northeast3-a --project ssu-agent-vertex-12345
```

실습이 끝나면 부하 분산기를 만든 리소스를 먼저 지우고 클러스터를 삭제합니다.

```bash
kubectl patch svc argocd-server -n argocd -p '{"spec":{"type":"ClusterIP"}}' 2>/dev/null   # 6-2 (B) 를 썼다면
kubectl delete -f GKE-ingress.yaml -f GKE-service-np.yaml -f GKE-service-lb.yaml --ignore-not-found
kubectl delete -f GKE-deployment-GCP.yaml          # PVC 삭제 시 Persistent Disk 도 삭제됨
gcloud container clusters delete suntaechung-k8s-cluster --zone asia-northeast3-a --project ssu-agent-vertex-12345
```

삭제 뒤 `gcloud compute disks list` · `gcloud compute forwarding-rules list` 로 남은 디스크 · 부하 분산기가 없는지 확인합니다.

---

## 8. 문제 해결

| 증상 | 원인 · 조치 |
|---|---|
| `Kubernetes Engine API has not been used ... or it is disabled` | `gcloud services enable container.googleapis.com` 후 1~2분 대기 |
| `executable gke-gcloud-auth-plugin not found` | `gcloud components install gke-gcloud-auth-plugin` |
| `Insufficient regional quota` · `ZONE_RESOURCE_POOL_EXHAUSTED` | 할당량 부족 · 영역 자원 부족 → `--machine-type` 이나 `--zone`(예: `asia-northeast3-b`) 변경 |
| 노드가 예상보다 많음 (6개) | `--region` 으로 만듦 → 삭제 후 `--zone` 으로 다시 생성 |
| Pod `ImagePullBackOff` · 403 | 노드 서비스 계정에 GAR 읽기 권한 없음 → 4절의 `artifactregistry.reader` 부여 |
| Pod `ImagePullBackOff` · `not found` | GAR 에 해당 태그가 없음 → `gcloud artifacts docker images list asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo --include-tags` |
| postgres Pod `Pending` | PVC 가 바인딩 안 됨 → `kubectl describe pvc todo-postgres-pvc` (`storageClassName: standard-rwo` 확인) |
| `Unauthorized` · `reauthentication` | gcloud 토큰 만료 → `gcloud auth login` |
| 엉뚱한 클러스터에 배포됨 | `kubectl config current-context` 확인 후 `use-context` 로 전환 |
| Argo CD 설치 중 `metadata.annotations: Too long` | `--server-side` 누락 → 6-1 명령으로 다시 적용 |
| `argocd login` 이 kind 쪽 Argo CD 에 붙음 | 두 클러스터 port-forward 가 같은 `localhost:8080` → 포트를 다르게 (예: `8081:443`) |
| Argo CD 앱 `ComparisonError: authentication required` | `todo-lab-config` PAT 누락 · 만료 → `argocd repo add ... --upsert` |
