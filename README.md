# SecureRAG Platform

SecureRAG is a local, portfolio-grade multi-tenant Retrieval-Augmented Generation (RAG) platform. Four FastAPI services provide authenticated ingestion and retrieval while security controls span application logic, the network, image supply chain, and Kubernetes admission.

It supports local Docker Compose and local `kind`; it is not presented as a production or managed-cluster deployment. See [the editable architecture diagram](docs/architecture.md), [threat model](docs/threat-model.md), and [local verification evidence](docs/evidence/verification-2026-12-12.md) for the boundaries, results, and remaining blocks.

## What makes it different

| Area | Control |
|------|---------|
| Tenant isolation | Tenant id comes only from the verified JWT; every vector query is filtered by it; tests prove tenant B can never retrieve tenant A data |
| LLM security | Prompt-injection detection, indirect-injection quarantine of documents, PII redaction on input and output, system-prompt canary, context-tag escaping |
| Supply chain | Gitleaks, Semgrep, Trivy, Syft SBOM, keyless Cosign signing, pinned GitHub Actions, Dependabot |
| Admission control | Kyverno `ImageValidatingPolicy` admits only images signed by this repo's workflow; `ValidatingPolicy` enforces pod hardening |
| Network | Cilium enforces default-deny; each call path (gateway to rag to qdrant ...) is allowed explicitly |
| GitOps | Argo CD app-of-apps; the cluster follows Git; secrets are created by Terraform, never committed |
| Quality gate | A golden-question retrieval gate fails CI when hit-rate drops |
| Observability | Metrics and dashboards are charted but Prometheus/Grafana is optional and disabled by default for small local nodes |

## Repository layout

```
services/{gateway,guardrail,ingest,rag}   FastAPI microservices, each with tests and a non-root Dockerfile
libs/common                               shared auth, chunking, embeddings, Qdrant access (tenant filter lives here)
eval/                                     sample documents, golden questions and the retrieval gate
charts/securerag                          Helm chart: deployments, network policies, ServiceMonitor, alerts, dashboard
gitops/                                   Argo CD apps (app-of-apps) and Kyverno policies
terraform/                                GitHub hardening, kind + Cilium, Argo CD, secrets
scripts/                                  configure, bump-image-tag, pin-actions, ollama-setup, demo
docs/                                     architecture, threat model, admission examples, portfolio copy
```

## Run it locally (no Kubernetes)

The offline path requires no model download and is the most repeatable local setup.

```bash
cp .env.example .env                      # set a unique JWT_SECRET
# In .env set: EMBED_PROVIDER=hash, EMBED_DIM=512, LLM_PROVIDER=echo
docker compose up --build -d
python3 scripts/demo.py                   # 10 security checks
docker compose down
```

For the optional real-model path, run `scripts/ollama-setup.sh`, then use `EMBED_PROVIDER=ollama`, `EMBED_DIM=768`, and `LLM_PROVIDER=ollama`. Ollama runs on the host, not in the cluster. This optional path is not implied by the offline demo.

## Run the tests

```bash
python3 -m venv .venv && source .venv/bin/activate
make install
make test        # unit tests for the shared library and all four services
make eval        # retrieval quality gate (offline, deterministic embeddings)
```

## Deploy on Kubernetes (kind + Cilium + Argo CD, lite mode for 8 GB machines)

The default configuration is deliberately small: offline hash embeddings and the echo LLM (no model server),
no Prometheus stack, and trimmed Argo CD and Kyverno installs. Real models run separately with Docker Compose.
Stop Docker Compose before starting the cluster (`docker compose down`).

```bash
scripts/configure.sh <your-github-username>          # fills owner placeholders (commit the result)

cd terraform
cp terraform.tfvars.example terraform.tfvars         # set github_owner
terraform init
terraform apply -target=kind_cluster.this            # cluster first: the kubectl provider needs its kubeconfig
terraform apply                                      # Cilium, Argo CD, secrets, root app
cd ..
```

Terraform only manages GitHub settings when `manage_github = true` (the repository must then be imported with
`terraform import 'github_repository.platform[0]' securerag-platform`). By default it assumes the repository already exists. Keep Terraform state private because it holds generated local secrets.

1. Run CI on `main` and make the four packages public.
2. Point the chart at a signed build: `scripts/bump-image-tag.sh <commit-sha-of-a-green-main-run>`, commit and push.
   Check the architectures first: `scripts/verify-multiarch.sh ghcr.io/<owner>/securerag-platform/rag:<commit-sha>`.
3. Before every Kubernetes command, use the repository kubeconfig and verify the context:

```bash
export KUBECONFIG="$PWD/terraform/kubeconfig"
test "$(kubectl config current-context)" = "kind-securerag"
kubectl -n argocd get applications
kubectl -n securerag get pods
```

   Do not inspect or modify an unrelated kind cluster.
4. Run the demo:

```bash
export KUBECONFIG=$PWD/terraform/kubeconfig
test "$(kubectl config current-context)" = "kind-securerag"
kubectl -n securerag port-forward svc/gateway 8080:8080
```

Keep the port-forward in the foreground. In a second terminal, export the same `KUBECONFIG`, verify `kind-securerag`, wait for `curl -fsS http://127.0.0.1:8080/healthz` to succeed, then run `python3 scripts/demo.py`.

Optional extras (need more memory):
- Prometheus and Grafana: move `gitops/optional/monitoring.yaml` to `gitops/apps/` and set `monitoring.enabled: true` in `charts/securerag/values.yaml`.
- Real models in the cluster: add `values-ollama.yaml` to `helm.valueFiles` in `gitops/apps/securerag.yaml`, and run Ollama on the host.

## Demo checklist

The demo script verifies: wrong credentials rejected, unauthenticated requests rejected, documents ingested per
tenant, a poisoned document quarantined, tenant B unable to retrieve tenant A's data, a prompt injection blocked,
PII redacted from answers, and burst traffic rate-limited.

## Admission-policy verification

Kyverno applies two policies in `securerag`:

- `securerag-pod-hardening` matches Pods labelled `app.kubernetes.io/part-of=securerag`. It requires `runAsNonRoot`, no privilege escalation, a read-only root filesystem, dropped `ALL` capabilities, CPU/memory limits, no `:latest`, and no host networking.
- `verify-signed-images` matches only `ghcr.io/pawarharsh05/securerag-platform/*`. It requires a valid keyless Cosign signature from this repository's main-branch CI workflow. An unrelated image such as `nginx` is outside the policy scope and is not a valid test.

Verify the known signed image, then use server-side dry runs. The examples leave no persistent workload.

```bash
export IMAGE=ghcr.io/pawarharsh05/securerag-platform/gateway:3f1fc0ea788e220a9867975c4a8ea6d8a5f5a29e
cosign verify --certificate-identity \
  'https://github.com/pawarharsh05/securerag-platform/.github/workflows/ci.yml@refs/heads/main' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' "$IMAGE"

export KUBECONFIG="$PWD/terraform/kubeconfig"
test "$(kubectl config current-context)" = "kind-securerag"
kubectl apply --dry-run=server -f docs/admission-examples/pod-hardening-denied.yaml
kubectl apply --dry-run=server -f docs/admission-examples/pod-hardening-allowed.yaml
```

The first manifest deliberately omits `readOnlyRootFilesystem` and should be denied for that exact policy message. The second is the compliant control and should be admitted. A missing `kyverno-svc` endpoint or a webhook connection failure is a controller-health failure, not proof of policy enforcement.

For an unsigned-image test, use an **existing, confirmed unsigned** tag under the exact protected GHCR path. Do not use a signed image with a different label, a nonexistent reference, or `nginx`. Publishing a temporary unsigned artifact requires verified registry access and explicit authorization, so it is not automated here.

## Troubleshooting

Backend problems return HTTP 503 with the reason in the response body, and `scripts/demo.py` prints it next to each failed check.

| Message contains | Meaning | Fix |
|------------------|---------|-----|
| `cannot reach Ollama` | Ollama is not running, or not reachable from the container | Start `ollama serve`; on Docker Desktop for Mac the default setting normally works |
| `Ollama ... returned HTTP 404` | The model is not pulled | `ollama pull nomic-embed-text` and `ollama pull llama3.2:1b` |
| `stores 512-dimension vectors but the embedder produces 768` | The embedding model changed after data was stored | For the intended local Compose environment only, remove its Qdrant volume and rebuild; this deletes that local development data |
| `Connection refused` on port 8080 | The gateway container is not running | `docker compose up -d`, then `docker compose ps -a` |
| `kyverno-svc` has no ready endpoint | The admission controller is unavailable | Verify the intended context, then check `kubectl -n kyverno get deploy,pods,svc,endpoints`; retain fail-closed policy behaviour and fix the GitOps source of truth |
| Repeated probe timeouts or node reboots | The local node is under pressure or Docker Desktop is restarting | Check node events and resource allocation; do not enable optional monitoring or host-model workloads until the node is stable |
| Cosign/signing retry fails | Public Sigstore services can be transiently unavailable | Check service status and retry CI. Do not make signing optional |

## Known limitations

- Guardrail detection is heuristic (regular expressions). It raises the cost of common attacks; it is not a complete defense.
- Services re-verify the JWT with a shared HS256 secret. A production setup would use an OIDC provider and asymmetric keys.
- The login endpoint uses demo users from a Kubernetes secret.
- Image promotion is manual (`bump-image-tag.sh` plus a pull request). Argo CD Image Updater or a bot could automate it.
- The CI retrieval gate uses deterministic hash embeddings so it runs offline; it guards chunking, tenant filtering and ranking
  logic. Run `EMBED_PROVIDER=ollama EMBED_DIM=768 python eval/run_eval.py` locally to measure the real embedding model.
- Qdrant has no API key; access is restricted by network policy only.
- The cluster is local (kind). Terraform state holds generated secrets, so keep it private or use a remote encrypted backend.
- Trivy scans the amd64 image; the arm64 image is built from the same Dockerfile.
- Optional Ollama and Prometheus/Grafana paths are not claimed as validated unless separately tested in the target environment.
