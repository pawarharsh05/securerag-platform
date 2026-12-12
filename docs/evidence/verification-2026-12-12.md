# Local verification evidence — 12 December 2026

Scope: local `kind-securerag`. This file records executed outcomes, not planned checks. No secret values are included.

## Passed

- `.venv/bin/python -m pytest` via `make test`: 53 tests passed across shared library, guardrail, ingest, RAG, and gateway suites.
- `python eval/run_eval.py --k 3 --min-hit-rate 0.95 --min-hit-rate-1 0.80`: hit@3 `1.00`; hit@1 `1.00`.
- `python -u scripts/demo.py` through a foreground gateway port-forward: **10/10 checks passed**. The run covered rejected bad credentials and unauthenticated access, two tenant ingests, document quarantine, tenant isolation, prompt-injection blocking, output PII redaction, and HTTP 429 rate limiting.
- The deployed `gateway`, `guardrail`, `ingest`, and `rag` images at tag `3f1fc0ea788e220a9867975c4a8ea6d8a5f5a29e` passed Cosign verification using the expected GitHub Actions certificate identity and GitHub OIDC issuer. Each image passed `scripts/verify-multiarch.sh` for `linux/amd64` and `linux/arm64`.
- Cilium agent was Ready and the live `securerag` namespace contained default deny, DNS, gateway, guardrail, ingest, RAG, and Qdrant NetworkPolicies. A non-persistent `kubectl exec` request from gateway to `guardrail:8080` timed out as expected because that direct path is not allowed.
- At a stable snapshot, Argo applications `root`, `kyverno`, `kyverno-policies`, `qdrant`, and `securerag` were all `Synced` / `Healthy`; gateway, guardrail, ingest, RAG, and Qdrant Pods were `1/1 Running`; the node was Ready; and `kyverno-svc` had a ready endpoint.

## Blocked / not passed

- The server-side dry run of `docs/admission-examples/pod-hardening-denied.yaml` did **not** reach the expected policy denial. It failed at the Kyverno image-policy webhook with `connect: connection refused`. No Pod was persisted.
- A follow-up recovery check found `kyverno-admission-controller` in `CrashLoopBackOff`, the background controller `Completed`, and no service endpoint. Therefore the compliant hardening control was not run and neither result is reported as an admission-policy pass.
- The node event history includes a `SystemOOM` event for the Argo CD application controller, repeated kubelet reboots, pod-sandbox changes, and cluster-wide probe timeouts. This is evidence of local-node instability; it is not evidence that Kyverno itself exceeded its memory limit.
- Unsigned-image admission was not tested. There was no independently confirmed existing unsigned image under the protected GHCR path, and no temporary registry artifact was published.

## GitOps correction prepared locally

- `gitops/apps/kyverno.yaml` now pins the resolved Kyverno chart `3.10.0`, disables unneeded report/background work for this validating-only local installation, and expands admission probe windows without changing fail-closed image verification.
- The official `kyverno` chart `3.10.0` linted and rendered successfully with these values. The generated admission controller has `--admissionReports=false`; no background-controller Deployment is rendered.
- `gitops/apps/qdrant.yaml` now pins its observed resolved chart revision `1.20.3`.

These source changes are local and not pushed, so Argo CD cannot reconcile them until a reviewed commit is published. No imperative live patch was used as a substitute.
