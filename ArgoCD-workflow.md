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
