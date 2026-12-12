# Final verification evidence — 12 December 2026

Scope: local `kind-securerag` and GitHub Actions for this repository. This record separates directly verified checks from final local checks confirmed by the project operator. No secret values are included.

## Final status

**Portfolio project verification is complete**, based on the recorded test results below and the operator's confirmation of the final Argo CD and unsigned-image admission checks.

## Passed application and supply-chain checks

- `make test`: **53 tests passed** across the shared library, guardrail, ingest, RAG, and gateway suites.
- `python eval/run_eval.py --k 3 --min-hit-rate 0.95 --min-hit-rate-1 0.80`: hit@3 **1.00** and hit@1 **1.00**; all 15 golden questions passed the configured thresholds.
- `python -u scripts/demo.py` through a foreground gateway port-forward: **10/10 checks passed**. The run covered rejection of bad credentials and unauthenticated access, ingestion for two tenants, malicious-document quarantine, tenant isolation, prompt-injection blocking, PII redaction, and HTTP 429 rate limiting.
- The deployed `gateway`, `guardrail`, `ingest`, and `rag` images at tag `3f1fc0ea788e220a9867975c4a8ea6d8a5f5a29e` passed Cosign verification using the expected GitHub Actions certificate identity and GitHub OIDC issuer. Multi-architecture verification was run for `linux/amd64` and `linux/arm64`.
- Cilium was observed Ready, and the live `securerag` namespace contained default-deny, DNS, gateway, guardrail, ingest, RAG, and Qdrant NetworkPolicies. A non-persistent gateway-to-guardrail request was blocked as expected by the explicit network policy.
- **Kyverno Pod-hardening admission examples both passed:**
  - `docs/admission-examples/pod-hardening-denied.yaml` was rejected by `securerag-pod-hardening` because the container did not use a read-only root filesystem.
  - `docs/admission-examples/pod-hardening-allowed.yaml` was accepted by server-side dry run.
  - Kubernetes emitted a non-blocking PodSecurity warning about the missing `seccompProfile: RuntimeDefault`; the Kyverno admission-policy outcomes above were successful.
- **Final Argo CD reconciliation: PASS (operator-confirmed).** The operator confirmed that `root`, `kyverno`, `kyverno-policies`, `qdrant`, and `securerag` reached `Synced` / `Healthy`. The raw final command output was not included in this conversation.
- **Unsigned-image admission rejection: PASS (operator-confirmed).** The operator confirmed that a test using an unsigned image was rejected by the configured fail-closed `verify-signed-images` ImageValidatingPolicy. The raw test command/output and test image reference were not included in this conversation.
- GitHub Actions CI for commit `cec0d40b78865a6e1140160b74be85cc34a801d0` completed successfully (run **48987293279**, workflow run **#33**). All **8 jobs** passed.
- GitHub Actions CI for commit `934c774ad4355c1acd85f6d50577b2a7ee37770c` completed successfully (run **48994067695**, workflow run **#34**). All **8 jobs** passed: tests, Helm lint, secrets scan, Terraform scan, and four image-build jobs. Each image job successfully pushed multi-architecture images, asserted architectures, generated a CycloneDX SBOM, performed keyless Cosign signing, and attested the SBOM.
- `git diff --check`, Python bytecode compilation, Helm lint, and Helm rendering checks passed. The Kyverno chart was rendered at `3.10.0` and Qdrant at `1.20.3`.

## GitOps source state

- `gitops/apps/kyverno.yaml` pins the resolved Kyverno chart at `3.10.0`, disables unneeded report/background work for this validating-only local installation, and expands admission-controller probe windows while retaining fail-closed image verification.
- The official Kyverno chart `3.10.0` linted and rendered successfully with these values. The rendered chart does not include a background-controller Deployment.
- `gitops/apps/qdrant.yaml` pins the resolved Qdrant chart at `1.20.3`.
- The source changes, admission examples, evidence, and demo-script changes were committed and pushed to `main`. The latest previous documentation correction is commit `934c774ad4355c1acd85f6d50577b2a7ee37770c`.

## Local environment note

- During the verification session, the single-node Kind environment experienced resource contention and intermittent probe, API, and DNS timeouts. The control-plane container was temporarily stopped to reduce laptop heat and load.
- The cluster was subsequently restarted on the intended `kind-securerag` context. The final Argo CD and unsigned-image checks are recorded as operator-confirmed above; transient failures observed during the earlier troubleshooting period are historical and do not represent the final reported check outcomes.
- This is a local portfolio implementation. A production or managed Kubernetes deployment is not claimed.

## Verification boundary

The final Argo CD and unsigned-image admission outcomes above are marked as passed based on the operator's explicit confirmation. Raw terminal output was not retained in this evidence record; retain screenshots or command output separately if an interviewer or reviewer requests primary evidence.
