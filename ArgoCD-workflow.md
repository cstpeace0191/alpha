# Argo CD 로 GKE 에 배포하기 — 진행 현황 · 남은 작업 · 이미지 다운로드

App 저장소 `cstpeace0191/todo-lab9` 의 CI 가 이미지를 만들고, Config 저장소 `cstpeace0191/todo-lab-config` 의 `newTag` 를 바꾸는 PR 을 열면,
GKE 클러스터의 Argo CD 가 그 변경을 클러스터에 반영(Sync)하는 GitOps 구성입니다.

| 항목 | 값 |
|---|---|
| App 저장소 | `cstpeace0191/todo-lab9` (Public) |
| Config 저장소 | `cstpeace0191/todo-lab-config` (Private) |
| GKE 컨텍스트 | `gke_ssu-agent-vertex-12345_asia-northeast3-a_suntaechung-k8s-cluster` |
| ghcr 이미지 | `ghcr.io/cstpeace0191/todo-lab:<SHA>` · `:main` (Public) |
| GAR 이미지 | `asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-lab:<SHA>` · `:main` (Public) |
| 배포 대상 | 네임스페이스 `todo-dev` · `todo-stg` · `todo-prod` (Argo CD Application `todo-dev` · `todo-stg` · `todo-prod`) |

```
 todo-lab9 (main push)
   └─ CI: test → docker build → publish ─┬─▶ ghcr.io/cstpeace0191/todo-lab:<SHA>
                                         ├─▶ GAR …/suntaechung-repo/todo-lab:<SHA>
                                         └─ promote ─▶ todo-lab-config 에 PR "promote(dev): todo-app <SHA>"
                                                         (overlays/dev/kustomization.yaml 의 newTag 변경)
 todo-lab-config (PR 머지)
   └─ Argo CD (GKE) ─ ApplicationSet "todo" ─┬─ todo-dev  : 자동 Sync
                                             ├─ todo-stg  : 자동 Sync
                                             └─ todo-prod : 수동 Sync (평일 10~18시 KST 창)
```

---

## 1. 지금까지 완료된 작업

| # | 작업 | 상태 | 확인 방법 |
|---|---|---|---|
| 1 | App 저장소 CI 워크플로 `ci-build-promote-publish.yml` — test · build · publish · promote | ✅ | Actions 탭 |
| 2 | ghcr push (`GITHUB_TOKEN`) · 이미지 경로를 실제 계정 `cstpeace0191` 로 수정 | ✅ | `ghcr.io/cstpeace0191/todo-lab` |
| 3 | GAR push — WIF pool/provider `github`, 서비스 계정 `gha-publisher`, GAR 저장소 `suntaechung-repo`, 저장소 Variable 2개 | ✅ | `gcloud artifacts docker images list …/suntaechung-repo --include-tags` |
| 4 | Secret `CONFIG_REPO_TOKEN` (todo-lab-config 쓰기용 PAT) | ✅ | `gh secret list -R cstpeace0191/todo-lab9` |
| 5 | Config 저장소 구조 — `base` · `overlays/{dev,stg,prod}` · `argocd/{project,applicationset,root-app,notifications-cm}.yaml` · `validate.yml` | ✅ | `todo-lab-config` main |
| 6 | 승격 PR 자동 생성 — #2 `4d6a641` · #3 `d58aa38` · #4 `8c4095e` (모두 dev, validate 통과) | ✅ | `gh pr list -R cstpeace0191/todo-lab-config --state all` |
| 7 | ghcr 패키지 · GAR 저장소 Public 공개 | ✅ | `GitHubRegistry-Configuration.md` · `GKE-workflow.md` 4-1 |
| 8 | GKE 클러스터 생성 (노드 2개) | ✅ | `kubectl get nodes` |
| 9 | GKE 에 Argo CD v3.6.1 설치 (Pod 7개 Running) | ✅ | `kubectl -n argocd get pods` |
| 10 | Argo CD 에 Private 저장소 `todo-lab-config` 등록 (읽기 전용 PAT) | ✅ | `argocd repo list` → Successful |
| 11 | AppProject `todo` · ApplicationSet `todo` 적용 → Application 3개 | ✅ | `argocd app list` |
| 12 | dev 승격 — PR #2 · #3 닫고 #4 머지 → `todo-dev` 자동 Sync | ✅ | 3-3 |
| 13 | stg 승격 — workflow_dispatch → PR #5 머지 → `todo-stg` 자동 Sync | ✅ | 3-4 |
| 14 | prod 승격 — workflow_dispatch → PR #6 머지 → `argocd app sync todo-prod` | ✅ | 3-4 |
| 15 | 3개 환경 모두 `todo-lab:8c4095e…` · Synced · Healthy · `/api/greeting` 응답 확인 | ✅ | 3-5 |

## 2. 현재 상태 · 남은 작업

세 환경 모두 **재빌드 없이 같은 이미지** `ghcr.io/cstpeace0191/todo-lab:8c4095e3f08b7ebb0e39ab75675a0740bc0c0a42` 로 배포되었습니다.

| Application | 상태 | Sync | Service | 접속 |
|---|---|---|---|---|
| `todo-dev` | Synced · Healthy | 자동 (prune · selfHeal) | ClusterIP | port-forward |
| `todo-stg` | Synced · Healthy | 자동 (prune · selfHeal) | ClusterIP | port-forward |
| `todo-prod` | Synced · Healthy | 수동 | LoadBalancer `34.64.252.42:80` | `http://34.64.252.42` (**HTTP 만**, 3-5-1) |

남은 작업 (모두 선택):

| 작업 | 절 |
|---|---|
| 배포 이미지를 ghcr 대신 GAR 로 바꾸기 | 4-3 |
| Sync 실패 알림 → GitHub `repository_dispatch` | 3-6 |
| prod 에 HTTPS 적용 (도메인 · 관리형 인증서 · Ingress) | 3-5-1 |
| 실습 종료 후 prod LoadBalancer 정리 (비용) | 3-7 |

---

## 3. 배포 절차 따라 하기 (수행한 순서)

먼저 GKE 컨텍스트와 Argo CD 로그인을 준비합니다 (자세한 내용은 `GKE-workflow.md` 6절).

```bash
kubectl config use-context gke_ssu-agent-vertex-12345_asia-northeast3-a_suntaechung-k8s-cluster
kubectl port-forward svc/argocd-server -n argocd 8080:443        # 별도 터미널에서 계속 실행
argocd admin initial-password -n argocd
argocd login localhost:8080 --username admin --insecure
```

### 3-1. Config 저장소 등록 (Private)

Argo CD 의 repo-server 가 `todo-lab-config` 를 clone 하려면 읽기 권한이 필요합니다.

1. GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate new token
   - Repository access: **Only select repositories** → `todo-lab-config`
   - Permissions: **Contents: Read-only** (Metadata 는 자동)
2. 등록 (`--password` 를 빼면 프롬프트에서 입력)

```bash
argocd repo add https://github.com/cstpeace0191/todo-lab-config.git --username cstpeace0191
argocd repo list            # CONNECTION STATUS: Successful
```

CLI 대신 Secret 으로도 등록할 수 있습니다 (Argo CD 가 라벨을 보고 저장소로 인식).

```bash
kubectl -n argocd create secret generic repo-todo-lab-config \
  --from-literal=type=git \
  --from-literal=url=https://github.com/cstpeace0191/todo-lab-config.git \
  --from-literal=username=cstpeace0191 \
  --from-literal=password=<PAT>
kubectl -n argocd label secret repo-todo-lab-config argocd.argoproj.io/secret-type=repository
```

> CI 의 `CONFIG_REPO_TOKEN` (쓰기 권한) 을 재사용하지 말고, **읽기 전용 PAT 를 따로** 만듭니다.

### 3-2. AppProject · ApplicationSet 적용

`todo-lab-config` 를 clone 한 폴더에서:

```bash
git clone https://github.com/cstpeace0191/todo-lab-config.git
cd todo-lab-config
kubectl apply -f argocd/project.yaml -f argocd/applicationset.yaml
argocd app list             # todo-dev · todo-stg · todo-prod
```

또는 App of Apps 하나만 적용하면, 이후 `argocd/` 폴더 변경도 Argo CD 가 스스로 반영합니다.

```bash
kubectl apply -f argocd/root-app.yaml        # todo-root → project.yaml · applicationset.yaml · notifications-cm.yaml
```

| 리소스 | 내용 |
|---|---|
| AppProject `todo` | 소스는 `todo-lab-config` 만, 대상은 `todo-*` 네임스페이스만, 리소스는 Namespace · Deployment · Service 만 허용. prod 는 평일 10:00~18:00 KST 에만 Sync 허용 (`manualSync: true` → 창 밖에서도 수동 Sync 는 가능) |
| ApplicationSet `todo` | `overlays/{dev,stg,prod}` → Application `todo-{env}` 생성. dev · stg 는 `automated` (prune · selfHeal), prod 는 수동 |

적용 직후에는 `newTag: main` 상태로 dev · stg 가 자동 Sync 됩니다 (`todo-lab:main` 이미지).

### 3-3. 첫 승격 — dev

승격 PR 은 같은 dev 대상으로 3개가 열려 있습니다. **가장 최신(#4) 만 머지**하고 나머지는 닫습니다.

```bash
gh pr close 2 -R cstpeace0191/todo-lab-config --delete-branch
gh pr close 3 -R cstpeace0191/todo-lab-config --delete-branch
gh pr merge 4 -R cstpeace0191/todo-lab-config --squash --delete-branch
```

머지하면 Argo CD 가 3분 이내(기본 폴링 주기)에 `todo-dev` 를 `todo-lab:8c4095e…` 로 동기화합니다. 바로 반영하려면:

```bash
argocd app get todo-dev --refresh
argocd app wait todo-dev --health --timeout 300
```

### 3-4. stg · prod 승격

dev 에서 검증한 **같은 SHA** 를 그대로 올립니다 (재빌드 없음). App 저장소에서 workflow_dispatch 로 실행합니다.

```bash
gh workflow run ci-build-promote-publish.yml -R cstpeace0191/todo-lab9 -f target_env=stg  -f image_tag=8c4095e3f08b7ebb0e39ab75675a0740bc0c0a42
# → todo-lab-config 에 "promote(stg)" PR → 머지 → todo-stg 자동 Sync

gh workflow run ci-build-promote-publish.yml -R cstpeace0191/todo-lab9 -f target_env=prod -f image_tag=8c4095e3f08b7ebb0e39ab75675a0740bc0c0a42
# → "promote(prod)" PR → 머지 → todo-prod 는 OutOfSync 로 대기 → 사람이 Sync
argocd app sync todo-prod
```

GUI: Actions → **CI · Publish · Promote** → **Run workflow** → target_env · image_tag 입력.

### 3-5. 동작 확인

```bash
argocd app list                                   # SYNC STATUS: Synced · HEALTH: Healthy
kubectl get deploy,svc,pods -n todo-dev -o wide
kubectl get deploy -n todo-dev -o jsonpath='{.items[0].spec.template.spec.containers[0].image}'; echo

# dev · stg 는 ClusterIP → port-forward
kubectl port-forward -n todo-dev svc/todo-app 8082:80
curl http://localhost:8082/api/greeting

# prod 는 overlay 에서 LoadBalancer
kubectl get svc todo-app -n todo-prod -w          # EXTERNAL-IP 할당 후
curl http://<EXTERNAL-IP>/api/greeting
```

롤백은 승격 PR 의 머지 커밋을 `git revert` (또는 GitHub 의 **Revert** 버튼) 하면 이전 SHA 로 돌아갑니다.

#### 3-5-1. prod 브라우저 접속 — `http://` 로 열기

prod Service 는 **80 포트(HTTP) 만** 엽니다. 443(HTTPS) 은 없습니다.

```bash
kubectl get svc todo-app -n todo-prod
# NAME       TYPE           CLUSTER-IP       EXTERNAL-IP    PORT(S)
# todo-app   LoadBalancer   34.118.234.244   34.64.252.42   80:30388/TCP
```

| 요청 | 결과 |
|---|---|
| `http://34.64.252.42/` · `/api/greeting` | 200 OK |
| `https://34.64.252.42/` | 연결 시간 초과 → 브라우저에 **This site can't be reached** |
| `kubectl port-forward service/todo-app -n todo-prod 2222:80` → `http://localhost:2222` | 정상 (LoadBalancer 를 거치지 않음) |

주소창에 IP 만 입력하거나 Chrome 의 HTTPS 우선 설정이 켜져 있으면 브라우저가 **자동으로 `https://` 로 접속**하므로 실패합니다.

1. 주소창에 **`http://34.64.252.42`** 를 직접 입력합니다 (자동완성의 `https://…` 를 고르지 않음).
2. 그래도 HTTPS 로 바뀌면 Chrome 설정 → 개인정보 및 보안 → 보안 → **"항상 보안 연결 사용"** 을 끄거나, 시크릿 창에서 `http://` 로 엽니다.
3. 학교 · 회사 네트워크가 외부 IP 의 80 포트를 막을 수도 있습니다 → 휴대폰 데이터망에서 `http://34.64.252.42` 로 열어 구분합니다.
4. 명령줄 확인: `curl -i http://34.64.252.42/api/greeting` (200 이면 LoadBalancer 는 정상).

HTTPS 로 서비스하려면 도메인 + 인증서가 필요합니다. GKE 에서는 Service 를 ClusterIP · NodePort 로 두고 **Ingress + Google 관리형 인증서(`ManagedCertificate`)** 를 붙이는 방식이 일반적입니다 (AppProject 화이트리스트에 Ingress · ManagedCertificate 추가 필요). 실습에서는 HTTP 로 충분합니다.

### 3-6. (선택) Sync 실패 알림

`argocd/notifications-cm.yaml` 은 Sync 실패 시 `todo-lab-config` 에 `repository_dispatch` (`argocd-sync-failed`) 를 보냅니다. 토큰을 Secret 으로 넣어야 동작합니다.

```bash
kubectl -n argocd patch secret argocd-notifications-secret --type merge \
  -p '{"stringData":{"github-token":"<todo-lab-config Contents: Read and write PAT>"}}'
kubectl apply -f argocd/notifications-cm.yaml     # root-app 을 썼다면 자동 적용됨
```

### 3-7. 실습 종료 후 정리 (prod LoadBalancer 비용)

prod 의 LoadBalancer 는 외부 IP · 부하 분산기 요금이 계속 나옵니다. 네임스페이스만 지우면 Argo CD 가 관리 중인 Application 이 남아 있어 다음 Sync 때 다시 생기므로, **Application 을 먼저 지웁니다** (cascade 로 리소스도 함께 삭제).

```bash
argocd app delete todo-prod --cascade -y          # Deployment · Service(LB) · 리소스 삭제
kubectl get ns todo-prod && kubectl delete ns todo-prod
```

단, ApplicationSet `todo` 가 `todo-prod` Application 을 **다시 만듭니다** (prod 는 수동 Sync 라 리소스는 생기지 않음). 완전히 없애려면 `applicationset.yaml` 의 목록에서 prod 를 빼거나, 전부 정리할 때 `kubectl delete -f argocd/applicationset.yaml` 로 지웁니다. 클러스터째 지우면(`GKE-workflow.md` 7절) 모두 사라집니다.

---

## 4. Argo CD 가 배포한 Pod 가 이미지를 받는 방법

Argo CD 는 이미지를 직접 받지 않습니다. Argo CD 는 매니페스트를 클러스터에 적용할 뿐이고, **이미지 pull 은 각 노드의 kubelet** 이 합니다.
따라서 "Argo CD 에서 이미지를 받으려면" = "GKE 노드가 그 레지스트리에서 받을 수 있으면" 됩니다.

| 레지스트리 | 현재 공개 범위 | GKE 노드 인증 | 추가 작업 |
|---|---|---|---|
| ghcr `ghcr.io/cstpeace0191/todo-lab` | Public | 필요 없음 (익명 pull) | **없음** — 현재 Config 저장소 그대로 동작 |
| GAR `…/suntaechung-repo/todo-lab` | Public | 같은 프로젝트라 노드 서비스 계정으로도 인증됨 | 이미지 이름만 GAR 로 바꾸면 됨 (4-3) |

### 4-1. GitHub(ghcr) 이미지 — 현재 설정

`base/deployment.yaml` 과 `overlays/*/kustomization.yaml` 이 이미 `ghcr.io/cstpeace0191/todo-lab` 을 씁니다. 패키지가 Public 이므로 **추가 설정 없이** 받아집니다.

```bash
kubectl kustomize overlays/dev | grep image:      # ghcr.io/cstpeace0191/todo-lab:<newTag>
```

**패키지를 Private 으로 둘 경우**에는 각 네임스페이스에 pull secret 이 필요합니다.

1. `read:packages` 권한 PAT(classic) 로 Secret 생성 (네임스페이스마다)

   ```bash
   for ns in todo-dev todo-stg todo-prod; do
     kubectl create namespace $ns --dry-run=client -o yaml | kubectl apply -f -
     kubectl -n $ns create secret docker-registry ghcr-secret \
       --docker-server=ghcr.io --docker-username=cstpeace0191 --docker-password=<read:packages PAT>
   done
   ```

2. `base/deployment.yaml` 의 Pod 템플릿에 추가

   ```yaml
       spec:
         imagePullSecrets:
           - name: ghcr-secret
   ```

- Secret 에는 토큰이 들어가므로 **Git 에 넣지 않고** 클러스터에 직접 만듭니다. AppProject `todo` 의 `namespaceResourceWhitelist` 에 Secret 이 없는 것도 같은 이유입니다 (Argo CD 가 Secret 을 관리하지 않음).
- Git 으로 관리하려면 Sealed Secrets · External Secrets(GCP Secret Manager) 같은 도구를 씁니다.

### 4-2. GAR 이미지 — 인증

GKE 노드는 프로젝트 기본 Compute 서비스 계정(`roles/editor` 보유)으로 **같은 프로젝트의 GAR** 에 자동 인증합니다. 게다가 `suntaechung-repo` 는 Public 이므로 어느 쪽이든 pull secret 이 필요 없습니다.

GAR 을 다시 Private 으로 바꿔도 GKE 에서는 계속 받아집니다 (kind 는 `gar-secret` 필요). 노드 서비스 계정을 최소 권한 계정으로 바꿨다면 `roles/artifactregistry.reader` 를 줍니다 (`GKE-workflow.md` 4절).

### 4-3. 배포 이미지를 GAR 로 바꾸기 (kustomize `newName`)

overlay 의 `images` 항목에 **`newName` 한 줄**을 추가합니다. `name` 은 ghcr 그대로 둡니다.

```yaml
# overlays/dev/kustomization.yaml  (stg · prod 도 같은 방식)
images:
  - name: ghcr.io/cstpeace0191/todo-lab                                                  # base 의 이미지 이름 (그대로)
    newName: asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-lab   # ← 추가
    newTag: main
```

렌더링 결과:

```bash
kubectl kustomize overlays/dev | grep image:
#   image: asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-lab:main
```

**왜 `name` 을 바꾸지 않나**: App 저장소 CI 의 promote job 은 `images[].name == ghcr.io/cstpeace0191/todo-lab` 인 항목의 `newTag` 만 고칩니다.
`name` 을 GAR 로 바꾸면 promote 가 `images[].name 이 … 인 항목이 정확히 1개여야 합니다` 로 실패합니다.
`newName` 을 추가하면 promote 는 그대로 `newTag` 만 바꾸고, 실제 배포 이미지는 GAR 의 같은 `<SHA>` 태그가 됩니다 (publish 가 ghcr 와 GAR 에 같은 태그로 push).

이 변경은 Config 저장소에 PR 로 올려 머지하면 Argo CD 가 반영합니다.

```bash
cd todo-lab-config
git switch -c chore/use-gar-image
# overlays/{dev,stg,prod}/kustomization.yaml 에 newName 추가
for e in dev stg prod; do kubectl kustomize overlays/$e | grep image:; done
git commit -am "chore: deploy images from GCP Artifact Registry"
git push -u origin chore/use-gar-image
gh pr create --fill
```

| 선택 | 장점 | 주의 |
|---|---|---|
| ghcr (현재) | 설정 그대로 · 무료 | GitHub 장애 · rate limit 영향, Private 이면 네임스페이스마다 pull secret |
| GAR (`newName`) | GKE 와 같은 리전 · 같은 프로젝트 → 빠르고 pull secret 불필요 | Public 이면 외부 다운로드 egress 비용, GAR push 가 실패하면 해당 SHA 가 없어 `ImagePullBackOff` |

---

## 5. 문제 해결

| 증상 | 원인 · 조치 |
|---|---|
| `argocd app list` 가 비어 있음 | ApplicationSet 미적용 → 3-2 |
| App `ComparisonError: authentication required` · `repository not found` | 저장소 미등록 · PAT 만료 · 권한 부족 → 3-1 다시 (`argocd repo add … --upsert`) |
| App `resource :Secret is not permitted in project todo` 등 | AppProject 화이트리스트에 없는 리소스 → `argocd/project.yaml` 의 `namespaceResourceWhitelist` 에 추가 |
| `todo-prod` Sync 거부 `blocked by sync window` | prod 창(평일 10~18시 KST) 밖의 자동 Sync → 수동 `argocd app sync todo-prod` 는 허용 |
| Pod `ImagePullBackOff` · `not found` | 해당 `<SHA>` 태그가 레지스트리에 없음 → publish job 성공 여부 · GAR 이미지 목록 확인 |
| Pod `ImagePullBackOff` · `unauthorized` · `403` | 레지스트리가 Private → 4-1 (ghcr) · 4-2 (GAR) |
| Pod `CrashLoopBackOff` · readOnly 파일시스템 오류 | `readOnlyRootFilesystem: true` → 쓰기 경로는 `/data` · `/tmp` (emptyDir) 만 가능 |
| prod 외부 IP 가 브라우저에서 `This site can't be reached` (port-forward 는 됨) | 브라우저가 `https://` 로 접속 — Service 는 HTTP(80) 만 → `http://34.64.252.42` 로 직접 입력 (3-5-1) |
| 승격 PR 머지 후에도 그대로 | Argo CD 폴링 대기(최대 3분) → `argocd app get todo-dev --refresh` |
| promote job `images[].name 이 … 인 항목이 정확히 1개여야` | overlay 의 `name` 을 바꿈 → `name` 은 ghcr 유지, `newName` 사용 (4-3) |


---

## 6. Config 저장소 선택(`CONFIG_REPO`)에 따라 클러스터 앱 자동 전환

워크플로의 `env.CONFIG_REPO` 한 줄을 Helm 저장소 ↔ Kustomize 저장소로 바꿔 `main` 에 push 하면, **비활성 저장소의 앱은 (있으면) 삭제하고 활성 저장소의 앱을 기동**합니다. 전환은 CI 가 아니라 **Argo CD 가 Git 을 읽어서** 합니다 (CI 는 여전히 클러스터에 접근하지 않습니다).

> **앱 이름 안내** — 이 절부터 Application 이름은 `todo-<저장소>-<env>` (`todo-helm-dev`, `todo-kustomize-stg` …) 입니다. 앞 절(1~5절)의 `todo-dev` · `todo-stg` · `todo-prod` 는 이 기능을 넣기 전의 이름(진행 기록)입니다. 배포되는 **네임스페이스**(`todo-dev` · `todo-stg` · `todo-prod`)는 그대로입니다.

### 6-1. 무엇을 하나

| 활성 `CONFIG_REPO` | 클러스터에 있게 되는 앱 | 있으면 삭제되는 앱 |
|---|---|---|
| `cstpeace0191/todo-lab-config_helm` | `todo-helm-dev`(자동 Sync) · `todo-helm-stg` · `todo-helm-prod`(수동 Sync) | `todo-kustomize-*` |
| `cstpeace0191/todo-lab-config_kustomize` | `todo-kustomize-dev`(자동 Sync) · `todo-kustomize-stg` · `todo-kustomize-prod`(수동 Sync) | `todo-helm-*` |

```diff
 env:
   IMAGE: ghcr.io/cstpeace0191/todo-lab
-  #CONFIG_REPO: cstpeace0191/todo-lab-config_kustomize
-  CONFIG_REPO: cstpeace0191/todo-lab-config_helm
+  CONFIG_REPO: cstpeace0191/todo-lab-config_kustomize
+  #CONFIG_REPO: cstpeace0191/todo-lab-config_helm
```

### 6-2. 구조

```
todo-lab9 / .github/workflows/ci-build-promote-publish.yml
     env.CONFIG_REPO: cstpeace0191/todo-lab-config_helm          ← 이 한 줄이 스위치
        │  ① git files generator 가 1분마다 이 파일을 Pull 해서 CONFIG_REPO 를 읽음
        ▼
ApplicationSet  todo-config-switch      (todo-lab9/argocd/config-switch.yaml · 클러스터에 1회 설치)
        │  ② Application todo-config 의 소스를 "CONFIG_REPO 저장소의 argocd/ 폴더" 로 지정
        ▼
Application  todo-config                (자동 Sync · prune)
        │  ③ 그 저장소 argocd/ 의 AppProject todo · RBAC · ApplicationSet 을 배포
        ▼
ApplicationSet  todo-helm  (또는 todo-kustomize)
        │  ④ elements(dev · stg · prod)마다 Application 생성
        ▼
Application  todo-helm-dev / -stg / -prod   ─▶  네임스페이스 todo-dev / todo-stg / todo-prod 의 Deployment · Service
```

`CONFIG_REPO` 가 바뀌면 ② 에서 `todo-config` 의 소스 저장소가 바뀌고, ③ 에서 **이전 저장소의 ApplicationSet 이 prune(삭제)** 됩니다. ApplicationSet 이 지워지면 그 Application 들이 지워지고, 템플릿의 finalizer(`resources-finalizer.argocd.argoproj.io`) 때문에 **Deployment · Service 까지 함께 삭제**됩니다. 새 저장소의 ApplicationSet 은 새로 만들어집니다.

### 6-3. 추가 · 변경한 파일

| 저장소 | 파일 | 내용 |
|---|---|---|
| `todo-lab9` | `argocd/config-switch.yaml` (신규) | 위 ①② 의 ApplicationSet `todo-config-switch`. 워크플로 파일을 git files generator 로 읽어 `todo-config` 를 만듦 |
| `todo-lab9` | `.github/workflows/ci-build-promote-publish.yml` | `CONFIG_REPO` 주석에 "Argo CD 도 읽는다 · 하나만 활성화" 안내 (동작 변경 없음) |
| Helm · Kustomize | `argocd/applicationset.yaml` | ApplicationSet 이름 `todo` → `todo-helm` / `todo-kustomize`, Application 이름 `todo-{{.env}}` → `todo-helm-{{.env}}` / `todo-kustomize-{{.env}}`, 라벨 `config`, **`auto`: dev 만 true** |
| Helm · Kustomize | `argocd/project.yaml` | `sourceRepos` 에 **두 저장소 모두** 허용 |
| Helm · Kustomize | `argocd/env-cleanup-rbac.yaml` | Hook 이 고칠 수 있는 이름을 새 이름으로 (`todo-helm` · `todo-helm-dev` · `todo-helm-stg` …) |
| Helm | `charts/todo-app/templates/cleanup-job.yaml` · `values.yaml` | Hook 스크립트가 이름을 `APP_PREFIX` · `APPSET_NAME` 환경변수로 받음 (`cleanup.appPrefix` · `cleanup.appSetName`) |
| Kustomize | `hooks/cleanup-previous/job.yaml` | 같은 환경변수 |

### 6-4. 이름 · 정책을 이렇게 정한 이유

| 결정 | 이유 |
|---|---|
| ApplicationSet · Application 이름을 저장소별로 분리 (`todo-helm-*` ≠ `todo-kustomize-*`) | 이름이 같으면(`todo`) 전환이 "삭제 후 생성" 이 아니라 **같은 앱의 소스만 바뀌는 것** 이 됩니다. 이름이 달라야 이전 저장소의 앱이 prune 되어 삭제되고 새 앱이 따로 생성됩니다. |
| 네임스페이스는 `todo-<env>` 그대로 | 두 저장소가 같은 네임스페이스를 씁니다. 전환 때 이전 앱이 리소스를 지우고 새 앱이 다시 채웁니다. |
| AppProject `todo` · Role `env-cleanup` 은 이름 공유, `sourceRepos` 는 양쪽 허용 | 전환 중에는 이전 저장소 앱이 삭제되는 동안 새 저장소 앱이 생성됩니다. 이전 저장소가 허용 목록에서 빠지면 삭제가 막힐 수 있어 둘 다 허용합니다. |
| `auto`: **dev 만 true**, stg · prod 는 false | 전환하면 dev 는 바로 떠야 하지만, **stg 가 자동 Sync 이면 Sync 즉시 PostSync Hook 이 dev 를 삭제**합니다 (5절 Hook 규칙: stg Sync → dev 삭제, prod Sync → dev · stg 삭제). |
| `todo-config` 에 `ignoreDifferences` + `RespectIgnoreDifferences=true` | Hook 이 ApplicationSet 의 `elements` 를 직접 고치므로, 자동 Sync 의 `selfHeal` 이 그것을 되돌리지 않게 합니다. |
| `todo-config` 의 `directory.exclude: {root-app.yaml,notifications-cm.yaml}` | `root-app.yaml`(App of Apps)은 같은 폴더를 두 앱이 관리하게 만들고, `notifications-cm.yaml` 은 클러스터의 알림 설정을 덮어씁니다. |

### 6-5. 설치 순서 (처음 한 번)

이미 `todo` ApplicationSet 으로 앱이 떠 있다면 **먼저 지우고** 전환기를 설치합니다. 새 구성의 어느 저장소에도 `todo` 라는 ApplicationSet 은 없으므로, 남겨 두면 같은 네임스페이스를 쓰는 옛 앱이 계속 남습니다.

```bash
# 1. 세 저장소의 변경을 main 에 커밋 · push
#    - todo-lab9 는 반드시 GitHub cstpeace0191/todo-lab9 로 push (전환기가 읽는 저장소 · Actions 가 도는 저장소).
#      소스를 받아 온 getting-started-todo-app-fastapi_mod 로 push 하면 안 됨 — 2026-12-02 확인 시점에
#      todo-lab9 main 의 워크플로 CONFIG_REPO 는 옛 값(cstpeace0191/todo-lab-config)이라, push 전에 설치하면 옛 값을 읽음
#    (todo-lab-config_helm · todo-lab-config_kustomize 의 argocd/ 새 파일이 main 에 있어야 todo-config 가 배포할 수 있음)

# 2. 기존 ApplicationSet 삭제 → 옛 앱 3개와 리소스가 함께 삭제됨 (finalizer)
kubectl -n argocd delete applicationset todo
kubectl -n argocd get applications            # No resources found 가 될 때까지 대기

# 3. 전환기 설치 (todo-lab9 폴더에서)
kubectl apply -f argocd/config-switch.yaml

# 4. 확인
kubectl -n argocd get applicationset,application
```

- 3번 직후 1분 이내에 `todo-config` 가 만들어지고, 현재 `CONFIG_REPO` 저장소의 `argocd/` 가 배포됩니다.
- 새 ApplicationSet 이 Application 3개를 만들고, `todo-<저장소>-dev` 는 자동 Sync 로 기동합니다. stg · prod 는 `OutOfSync / Missing` 으로 대기합니다.

### 6-6. 평소 전환하는 방법

1. 워크플로의 `CONFIG_REPO` 두 줄 중 하나를 주석 처리하고 다른 줄을 활성화합니다 (6-1 의 diff).
2. `main` 에 커밋 · push 합니다.
3. 약 1~4분 안에 전환됩니다. 바로 반영하려면:
   ```bash
   kubectl -n argocd annotate applicationset todo-config-switch argocd.argoproj.io/application-set-refresh=true --overwrite
   kubectl -n argocd annotate application todo-config argocd.argoproj.io/refresh=hard --overwrite
   ```
4. 확인:
   ```bash
   kubectl -n argocd get applicationset,application
   kubectl -n argocd get application todo-config -o jsonpath='{.spec.source.repoURL}{"\n"}'
   ```

### 6-7. 전환할 때 일어나는 일 (예: helm → kustomize)

| 순서 | 누가 | 동작 |
|---|---|---|
| 1 | 사람 | `CONFIG_REPO` 를 kustomize 로 바꿔 push |
| 2 | ApplicationSet `todo-config-switch` | (최대 1분) 워크플로 파일을 다시 읽어 `env.CONFIG_REPO` 가 바뀐 것을 감지 |
| 3 | 〃 | Application `todo-config` 의 소스를 `todo-lab-config_kustomize` 의 `argocd/` 로 변경 |
| 4 | application-controller (`todo-config`) | 새 저장소의 AppProject · RBAC · ApplicationSet `todo-kustomize` 를 적용하고, 새 저장소에 없는 **ApplicationSet `todo-helm` 을 prune** (prune 은 마지막에 수행) |
| 5 | ApplicationSet 컨트롤러 | `todo-helm` 이 지워지며 `todo-helm-dev/stg/prod` 삭제 → finalizer 가 `todo-dev/stg/prod` 네임스페이스의 Deployment · Service 삭제 |
| 6 | ApplicationSet `todo-kustomize` | `todo-kustomize-dev/stg/prod` 생성 → dev 는 자동 Sync 로 기동, stg · prod 는 대기 |
| 7 | 사람 | 필요하면 stg · prod 를 Sync (5절 Hook 규칙 적용) |

### 6-8. 주의할 점

| 항목 | 내용 |
|---|---|
| **prod 도 삭제됩니다** | 비활성 저장소의 **세 앱 모두** 삭제됩니다. 전환하면 prod 의 Deployment · Service(LoadBalancer)가 지워져 **서비스가 중단**되고 외부 IP 가 해제됩니다. 새 prod 는 수동 Sync 이고 **외부 IP 가 새로 할당**됩니다. |
| **데이터 유실** | 볼륨이 `emptyDir`(SQLite) 라서 삭제된 앱의 데이터는 복구되지 않습니다. |
| **삭제와 기동이 겹칠 수 있음** | 같은 네임스페이스를 쓰므로, 새 dev 의 자동 Sync 가 이전 앱의 삭제와 동시에 일어나면 일부 리소스가 지워졌다 다시 만들어질 수 있습니다. `selfHeal` 이 복구하며, 그래도 `Missing` 이면 `argocd app sync todo-<저장소>-dev` 로 다시 Sync 합니다. |
| **argocd/ 파일이 먼저 push 되어 있어야 함** | 전환 대상 저장소의 `main` 에 새 `applicationset.yaml`(이름 `todo-helm` · `todo-kustomize`)이 없으면 `todo-config` 가 옛 이름을 배포합니다. |
| **읽는 저장소는 `cstpeace0191/todo-lab9` 의 `main`** | 전환기는 GitHub Actions 가 도는 `todo-lab9` 저장소의 워크플로를 읽습니다. 소스를 받아 온 `getting-started-todo-app-fastapi_mod` 나 로컬 파일만 고쳐서는 전환되지 않고, **`todo-lab9` 로 push 해야** 합니다. |
| **워크플로 파일이 깨지면 전환되지 않음** | Argo CD 가 이 파일을 YAML 로 읽습니다. 문법 오류 · `CONFIG_REPO` 줄 두 개 활성화(키 중복) · 파일 이름 변경이면 generator 가 오류를 냅니다 → `kubectl -n argocd describe applicationset todo-config-switch` 의 Conditions. |
| **`todo-root`(App of Apps) 와 함께 쓰지 마세요** | 같은 `argocd/` 폴더를 `todo-config` 와 `todo-root` 가 함께 관리하게 됩니다. |
| **네임스페이스는 남음** | 앱을 지워도 `todo-dev` 등 Namespace 는 빈 채로 남습니다. |
| **승격 PR 의 대상** | 전환은 클러스터만 바꿉니다. 승격 PR 은 `CONFIG_REPO` 저장소로 올라가므로, 해당 저장소가 `CONFIG_REPO_TOKEN`(PAT)의 대상에 포함되어 있어야 합니다. |
| **전환 후 Hook 의 이름** | Helm 은 `cleanup.appPrefix` · `cleanup.appSetName`, Kustomize 는 Job 환경변수가 `todo-helm` / `todo-kustomize` 입니다. 이름을 바꾸면 RBAC 의 `resourceNames` 도 함께 바꿉니다. |

### 6-9. 검증한 것과 하지 않은 것

| 구분 | 내용 |
|---|---|
| ✅ 확인함 | `yq` 로 워크플로의 `env.CONFIG_REPO` 를 읽으면 `cstpeace0191/todo-lab-config_helm` · 두 저장소 모두 `helm lint --strict` / `kubectl kustomize` 렌더링 통과 · Hook 스크립트 문법(`sh -n`) · 새 Job 환경변수(`APP_PREFIX` · `APPSET_NAME`) · `config-switch.yaml` · 두 저장소의 `project` · `rbac` · `applicationset` 을 **서버 dry-run**(적용 없이 스키마 검증)으로 통과 |
| ⚠️ 확인하지 못함 | 실제 클러스터에서 git files generator 가 워크플로 YAML 을 읽는 동작, `todo-config` 가 소스를 바꿀 때의 prune · 삭제 순서와 겹침. 설치 후 첫 전환은 prod 가 지워져도 괜찮은 때에 한 번 시험하세요. |

### 6-10. 되돌리기

```bash
# 전환 기능만 끄기 (이미 떠 있는 앱은 남음: todo-config 에 finalizer 가 없으므로 리소스는 지워지지 않음)
kubectl -n argocd delete applicationset todo-config-switch
```

- 이후에는 남아 있는 ApplicationSet(`todo-helm` 또는 `todo-kustomize`)을 직접 관리하거나, 원하는 저장소의 `argocd/applicationset.yaml` 을 `kubectl apply` 합니다.
- 완전히 비우려면 `kubectl -n argocd delete applicationset todo-helm todo-kustomize --ignore-not-found` (앱과 리소스도 함께 삭제됩니다).
