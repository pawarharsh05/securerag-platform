# Portfolio copy

## GitHub project summary

SecureRAG is a local multi-tenant RAG platform built from four FastAPI services. It combines JWT-derived tenant isolation, injection and PII guardrails, tenant-filtered Qdrant retrieval, Cilium network policy, Argo CD GitOps, and a signed multi-architecture image pipeline configured for Kyverno admission policies.

## LinkedIn project entry

Built SecureRAG, a local Kubernetes RAG platform that treats tenant boundaries and LLM safety as first-class design constraints. The system separates gateway, ingestion, retrieval, and guardrail services; derives tenant identity solely from verified JWTs; quarantines suspicious documents; redacts supported PII; and fails closed when guardrail checks are unavailable. The delivery path includes Cilium, Argo CD, Trivy, SBOM generation, keyless Cosign signing, and Kyverno admission-policy configuration.

## LinkedIn launch post

I built SecureRAG to practice the pieces that make an LLM application safer to operate, not just easier to demo. It is a four-service, multi-tenant RAG platform where the tenant comes from a verified JWT, vector search is tenant-filtered, documents are scanned for indirect prompt injection, and answers pass output checks before being returned.

On the platform side, I used local kind with Cilium and Argo CD, plus a CI path with multi-architecture images, vulnerability scanning, SBOMs, and keyless Cosign signatures checked by Kyverno at admission. The project is deliberately local and uses an offline hash/echo mode for repeatable testing; real Ollama and monitoring remain optional paths. The repository includes the architecture, threat model, retrieval-quality gate, and policy-test examples.

## Resume bullets

- Built a four-service, multi-tenant RAG platform with JWT-derived tenant identity and mandatory tenant-filtered vector retrieval, backed by unit tests for isolation and forged-token handling.
- Implemented guardrails for direct and indirect prompt injection, document quarantine, PII redaction, system-prompt canary protection, and fail-closed guardrail outages.
- Delivered a local kind GitOps stack with Cilium NetworkPolicies, Argo CD, Kyverno admission policies, and signed GHCR image verification.
- Verified a 10/10 local Kubernetes security and functionality demo on 12 December 2026, covering authentication, ingestion, tenant isolation, injection blocking, PII redaction, and rate limiting.
- Added a CI retrieval gate with hit@3 >= 0.95 and hit@1 >= 0.80 plus multi-architecture image builds, Trivy CRITICAL gating, CycloneDX SBOMs, and keyless Cosign signing/attestation.

## Short interview explanation

SecureRAG separates internet-facing authentication, document ingestion, retrieval, and guardrails so each responsibility is explicit. The most important security choice is that a client never chooses its own tenant: services derive it from a verified JWT, and the shared vector-store layer always adds the Qdrant filter. Retrieved text is treated as untrusted input to the model, while documents and responses are both checked for common LLM risks.

For delivery, the trade-off is a deliberately small local kind environment. The default mode uses deterministic hash embeddings and an echo LLM so the core behaviour can be tested without a model server. Cilium restricts traffic, Argo CD reconciles source-controlled manifests, and Kyverno is configured to enforce signed project images and hardened Pods. Verified local evidence includes the 10/10 Kubernetes demo on 12 December 2026 and the configured CI gates. Host-side Ollama and monitoring are optional rather than presented as production-validated capabilities.
