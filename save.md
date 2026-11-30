# ci-build-promote-publish.yml — GCP Artifact Registry 추가 push

`publish` job 이 ghcr.io 에 이어 GCP Artifact Registry 에도 같은 이미지를 push 하도록 [ci-build-promote-publish.yml](.github/workflows/ci-build-promote-publish.yml) 을 수정했습니다.

- 대상: `asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-lab` (`:<SHA>` · `:main`)
- 상태: actionlint 검사 통과. 실제 실행 · 커밋 · push 는 아직 하지 않음.

> **⚠️ 선행 조건 — 결제(billing) 꺼짐**
> GCP 프로젝트 `ssu-agent-vertex-12345` 의 결제가 꺼져 있어(`billingEnabled: False`, 결제 계정은 연결됨) Artifact Registry API 호출이 `BILLING_DISABLED` 로 거부됩니다. 설정을 마쳐도 결제를 켜기 전에는 push 가 실패합니다.
> 해결: https://console.developers.google.com/billing/enable?project=ssu-agent-vertex-12345 에서 결제 사용 설정.

## 1. 수정 내용

### env

```yaml
GAR_REGISTRY: asia-northeast3-docker.pkg.dev
GAR_IMAGE: asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-lab
```

### publish job

- 권한에 `id-token: write` 추가 — GitHub OIDC 토큰으로 GCP 에 인증(Workload Identity Federation)하므로 서비스 계정 키 파일이나 Secret 이 필요 없습니다.
- ghcr push 다음에 아래 순서로 실행합니다.
  1. `google-github-actions/auth` (v3.0.0, SHA `7c6bc770…` 고정) 로 인증하고 단기 access token(기본 1시간)을 받습니다.
  2. `docker login asia-northeast3-docker.pkg.dev` — 사용자 이름은 `oauth2accesstoken`.
  3. 이미 `docker load` 한 그 이미지에 `docker tag` 로 GAR 태그를 붙여 `:<SHA>` · `:main` 을 push 합니다. **다시 빌드하지 않습니다.**
- 저장소 변수 `GCP_WIF_PROVIDER` · `GCP_SERVICE_ACCOUNT` 가 없으면 GAR 단계는 건너뛰고 notice 만 남깁니다. 그래서 GCP 설정 전에도 ghcr push 와 승격은 그대로 동작합니다.
- 승격 대상(`newTag`)은 계속 ghcr 이미지(`env.IMAGE`)입니다. GAR 에는 같은 이미지가 복사본으로 올라갈 뿐입니다.

```yaml
      - name: Authenticate to Google Cloud (Workload Identity Federation)
        id: gcp
        if: vars.GCP_WIF_PROVIDER != '' && vars.GCP_SERVICE_ACCOUNT != ''
        uses: google-github-actions/auth@7c6bc770dae815cd3e89ee6cdf493a5fab2cc093  # v3.0.0
        with:
          workload_identity_provider: ${{ vars.GCP_WIF_PROVIDER }}
          service_account: ${{ vars.GCP_SERVICE_ACCOUNT }}
          token_format: access_token
      - uses: docker/login-action@8aa5831fb8d48d8f76594c7ddde61ae58019f550  # v4.8.0
        if: steps.gcp.outcome == 'success'
        with:
          registry: ${{ env.GAR_REGISTRY }}
          username: oauth2accesstoken
          password: ${{ steps.gcp.outputs.access_token }}
      - name: Push to Artifact Registry (:<SHA> · :main)
        if: steps.gcp.outcome == 'success'
        env:
          SHA: ${{ github.sha }}
        run: |
          for t in "$SHA" main; do
            docker tag "$IMAGE:$t" "$GAR_IMAGE:$t"
            docker push "$GAR_IMAGE:$t"
          done
```

## 2. GCP 설정 (결제를 켠 뒤 한 번)

현재 프로젝트에 있는 workload identity pool 은 GKE 용(`ssu-agent-vertex-12345.svc.id.goog`) 하나뿐이라 GitHub 용 pool 을 새로 만듭니다.

```bash
P=ssu-agent-vertex-12345; PN=1008280623664; REPO=cstpeace0191/todo-lab9
SA=github-publisher@$P.iam.gserviceaccount.com

# ① GitHub OIDC 를 믿는 pool · provider — 이 저장소에서 온 토큰만 받는다
gcloud iam workload-identity-pools create github --project=$P --location=global
gcloud iam workload-identity-pools providers create-oidc todo-lab9 --project=$P --location=global \
  --workload-identity-pool=github --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping=google.subject=assertion.sub,attribute.repository=assertion.repository \
  --attribute-condition="assertion.repository=='$REPO'"

# ② push 전용 서비스 계정 — suntaechung-repo 에만 쓰기 권한 (최소 권한)
gcloud iam service-accounts create github-publisher --project=$P
gcloud artifacts repositories add-iam-policy-binding suntaechung-repo --project=$P \
  --location=asia-northeast3 --member=serviceAccount:$SA --role=roles/artifactregistry.writer

# ③ todo-lab9 워크플로가 이 서비스 계정을 가장(impersonate)할 수 있게
gcloud iam service-accounts add-iam-policy-binding $SA --project=$P --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PN/locations/global/workloadIdentityPools/github/attribute.repository/$REPO"

# ④ 저장소 변수 등록 — 비밀이 아니므로 Secret 이 아닌 Variables
gh variable set GCP_WIF_PROVIDER    -R $REPO -b "projects/$PN/locations/global/workloadIdentityPools/github/providers/todo-lab9"
gh variable set GCP_SERVICE_ACCOUNT -R $REPO -b "$SA"
```

## 3. 다음 단계

1. 결제 사용 설정
2. 위 GCP 설정 실행
3. 워크플로 커밋 · push → publish job 로그에서 GAR push 확인
4. 확인: `gcloud artifacts docker images list asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-lab --include-tags`
