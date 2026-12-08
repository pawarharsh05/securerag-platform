# SecureRAG Platform

A multi-tenant Retrieval-Augmented Generation (RAG) platform built as four microservices and delivered
the way a security-conscious team would run it: every image is scanned, signed and verified at admission,
traffic is zero-trust, deployments are GitOps, and LLM-specific risks have their own guardrails.

```mermaid
flowchart LR
    U[Client] -->|JWT| GW[gateway<br/>auth, rate limit]
    GW --> RAG[rag<br/>retrieve + answer]
    GW --> ING[ingest<br/>chunk + embed]
    RAG -->|check input / output| GR[guardrail<br/>injection + PII]
    ING -->|scan document| GR
    RAG -->|tenant-filtered search| Q[(Qdrant)]
    ING -->|upsert with tenant_id| Q
    RAG --> O[Ollama<br/>host, Metal GPU]
    ING --> O
    subgraph Platform
      A[Argo CD<br/>GitOps] --- K[Kyverno<br/>signed images + pod hardening]
      C[Cilium<br/>NetworkPolicy] --- P[Prometheus + Grafana]
    end
```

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
| Observability | Prometheus metrics per service, alerts, Grafana dashboard |

## Repository layout

```
services/{gateway,guardrail,ingest,rag}   FastAPI microservices, each with tests and a non-root Dockerfile
libs/common                               shared auth, chunking, embeddings, Qdrant access (tenant filter lives here)
eval/                                     sample documents, golden questions and the retrieval gate
charts/securerag                          Helm chart: deployments, network policies, ServiceMonitor, alerts, dashboard
gitops/                                   Argo CD apps (app-of-apps) and Kyverno policies
terraform/                                GitHub hardening, kind + Cilium, Argo CD, secrets
scripts/                                  configure, bump-image-tag, pin-actions, ollama-setup, demo
docs/threat-model.md                      threats, controls and OWASP LLM Top 10 mapping
```

## Run it locally (no Kubernetes)

```bash
cp .env.example .env                      # set JWT_SECRET (openssl rand -hex 32)
scripts/ollama-setup.sh                   # pull models; start Ollama with OLLAMA_HOST=0.0.0.0:11434
docker compose up --build -d
python3 scripts/demo.py                   # 10 security checks
```

To run without any model download, set `EMBED_PROVIDER=hash`, `EMBED_DIM=512` and `LLM_PROVIDER=echo` in `.env`.

## Run the tests

```bash
python3 -m venv .venv && source .venv/bin/activate
make install
make test        # unit tests for the shared library and all four services
make eval        # retrieval quality gate (offline, deterministic embeddings)
```

## Deploy on Kubernetes (kind + Cilium + Argo CD)

```bash
scripts/configure.sh <your-github-username>          # fills owner placeholders

export GITHUB_TOKEN=<token with repo and read:org scopes>
cd terraform
cp terraform.tfvars.example terraform.tfvars         # set github_owner
terraform init
terraform apply -target=kind_cluster.this            # cluster first: the kubectl provider needs its kubeconfig
terraform apply                                      # repo, Cilium, Argo CD, secrets, root app
cd ..

git init -b main && git add . && git commit -m "Initial commit"
git remote add origin https://github.com/<your-github-username>/securerag-platform.git
git push -u origin main
```

1. Wait for the `ci` workflow on `main`. Its summary lists the commit tag and the signed digest of each image.
2. Make the four packages public (GitHub profile, Packages, each package, Package settings, Change visibility).
3. Check the image has both architectures (the CI job already enforces it): `scripts/verify-multiarch.sh ghcr.io/<owner>/securerag-platform/rag:<commit-sha>`.
   Then point the chart at the signed build and push: `scripts/bump-image-tag.sh <commit-sha>`, commit, push.
4. Watch Argo CD sync: `kubectl -n argocd get applications`.
   Admin password: `kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d`
5. Enable branch protection: `cd terraform && terraform apply -var enable_branch_protection=true`.
6. Start Ollama on the host (`scripts/ollama-setup.sh`), then:

```bash
export KUBECONFIG=$PWD/terraform/kubeconfig
kubectl -n securerag port-forward svc/gateway 8080:8080 &
python3 scripts/demo.py
```

Grafana: `kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80` (user `admin`, password from the `grafana-admin` secret).

## Demo checklist

The demo script verifies: wrong credentials rejected, unauthenticated requests rejected, documents ingested per
tenant, a poisoned document quarantined, tenant B unable to retrieve tenant A's data, a prompt injection blocked,
PII redacted from answers, and burst traffic rate-limited. For the admission story, also try
`kubectl -n securerag run rogue --image=nginx` and a pod with an unsigned image from your registry path.

## Troubleshooting

Backend problems return HTTP 503 with the reason in the response body, and `scripts/demo.py` prints it next to each failed check.

| Message contains | Meaning | Fix |
|------------------|---------|-----|
| `cannot reach Ollama` | Ollama is not running, or not reachable from the container | Start `ollama serve`; on Docker Desktop for Mac the default setting normally works |
| `Ollama ... returned HTTP 404` | The model is not pulled | `ollama pull nomic-embed-text` and `ollama pull llama3.2:1b` |
| `stores 512-dimension vectors but the embedder produces 768` | The embedding model changed after data was stored | `docker compose down -v`, then `docker compose up -d` |
| `Connection refused` on port 8080 | The gateway container is not running | `docker compose up -d`, then `docker compose ps -a` |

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
