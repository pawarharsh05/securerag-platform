# Verification evidence — 12 December 2026

Scope: local `kind-securerag` and GitHub Actions for this repository. This file distinguishes checks that passed from infrastructure state that could not be kept stable. No secret values are included.

## Passed application and supply-chain checks

- `make test`: **53 tests passed** across the shared library, guardrail, ingest, RAG, and gateway suites.
- `python eval/run_eval.py --k 3 --min-hit-rate 0.95 --min-hit-rate-1 0.80`: hit@3 **1.00** and hit@1 **1.00**; all 15 golden questions passed the configured thresholds.
- `python -u scripts/demo.py` through a foreground gateway port-forward: **10/10 checks passed**. The run covered rejection of bad credentials and unauthenticated access, ingestion for two tenants, malicious-document quarantine, tenant isolation, prompt-injection blocking, PII redaction, and HTTP 429 rate limiting.
- The deployed `gateway`, `guardrail`, `ingest`, and `rag` images at tag `3f1fc0ea788e220a9867975c4a8ea6d8a5f5a29e` passed Cosign verification using the expected GitHub Actions certificate identity and GitHub OIDC issuer. Multi-architecture verification was run for `linux/amd64` and `linux/arm64`.
- Cilium was observed Ready, and the live `securerag` namespace contained default-deny, DNS, gateway, guardrail, ingest, RAG, and Qdrant NetworkPolicies. A non-persistent gateway-to-guardrail request was blocked as expected by the explicit network policy.
- **Kyverno Pod-hardening admission examples both passed after the admission controller recovered:**
  - `docs/admission-examples/pod-hardening-denied.yaml` was rejected by `securerag-pod-hardening` because the container did not use a read-only root filesystem.
  - `docs/admission-examples/pod-hardening-allowed.yaml` was accepted by server-side dry run.
  - Kubernetes emitted a non-blocking PodSecurity warning about the missing `seccompProfile: RuntimeDefault`; the Kyverno admission-policy outcomes above were successful.
- The deployed application snapshot after recovery showed gateway, guardrail, ingest, RAG, and Qdrant Pods Running, and the Kyverno admission service had a ready endpoint.
- GitHub Actions CI for commit `cec0d40b78865a6e1140160b74be85cc34a801d0` completed successfully (run **48987293279**, workflow run **#33**). All **8 jobs** passed: Helm lint, secrets scan, Terraform scan, tests, and four image-build jobs. The workflow includes Semgrep, Gitleaks, Checkov, Trivy CRITICAL gating, CycloneDX SBOM generation, and keyless Cosign signing/attestation.
- `git diff --check`, Python bytecode compilation, Helm lint, and Helm rendering checks passed. The Kyverno chart was rendered at `3.10.0` and Qdrant at `1.20.3`.

## GitOps source state

- `gitops/apps/kyverno.yaml` pins the resolved Kyverno chart at `3.10.0`, disables unneeded report/background work for this validating-only local installation, and expands admission-controller probe windows while retaining fail-closed image verification.
- The official Kyverno chart `3.10.0` linted and rendered successfully with these values. The rendered chart does not include a background-controller Deployment.
- `gitops/apps/qdrant.yaml` pins the resolved Qdrant chart at `1.20.3`.
- These source changes, the admission examples, evidence, and demo-script changes were committed and pushed to `main` in commit `cec0d40b78865a6e1140160b74be85cc34a801d0`. The working tree was confirmed clean at that point.

## Local cluster limitation at the end of verification

- The local single-node Kind environment later became unstable under sustained host/container resource contention. Probe timeouts affected Argo CD, Kubernetes control-plane components, Cilium, CoreDNS, Qdrant, and application Pods; the Argo CD Applications eventually reported `Unknown` sync status.
- During diagnosis, the Kind node showed high memory and especially I/O pressure, active swap-in/swap-out, and elevated CPU I/O wait. The cgroup counters did **not** report OOM kills. This is recorded as local-node resource contention, not as a demonstrated application or Kyverno memory-limit failure.
- The Kind control-plane container was stopped to reduce laptop heat and load. Therefore a final Argo CD reconciliation after the last local changes is **not claimed**. Previously observed healthy/synced snapshots do not establish the final state after the cluster became unstable.

## Not tested

- Unsigned-image admission was not tested. There was no independently confirmed existing unsigned image under the exact protected GHCR path, and no temporary registry artifact was published. Do not treat a signed image or an unrelated image such as `nginx` as an unsigned-image test.
- A production or managed Kubernetes deployment was not tested; this project is intentionally documented as a local portfolio implementation.
