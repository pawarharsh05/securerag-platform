# Architecture

```mermaid
flowchart LR
  Client[Client] -->|credentials| Gateway[gateway]
  Gateway -->|JWT HS256 issue| Client
  Client -->|Bearer JWT| Gateway

  subgraph Kind[local kind cluster: securerag namespace]
    Gateway -->|/v1/documents + JWT| Ingest[ingest]
    Gateway -->|/v1/query + JWT| RAG[rag]
    Ingest -->|scan document| Guardrail[guardrail]
    RAG -->|check input and output| Guardrail
    Ingest -->|tenant_id from verified JWT| Qdrant[(Qdrant)]
    RAG -->|mandatory tenant-filtered search| Qdrant
    RAG -->|untrusted context in tags| LLM[LLM provider]
    Ingest -->|embedding provider| Embedding[embedding provider]

    Cilium[Cilium NetworkPolicies\ndefault deny + explicit paths]
    Kyverno[Kyverno\nfail-closed signature + hardening admission]
    Argo[Argo CD\napp-of-apps GitOps]
  end

  LLM -. optional host call .-> Ollama[Ollama on Mac host]
  Embedding -. optional host call .-> Ollama

  Source[Source on main] --> CI[GitHub Actions]
  CI -->|tests, Semgrep, Gitleaks| CI
  CI -->|build linux/amd64 + linux/arm64| Registry[GHCR]
  CI -->|Trivy, CycloneDX SBOM, keyless Cosign sign + attest| Registry
  Registry -->|protected project images| Kyverno
  Argo -->|sync chart, Qdrant, Kyverno policies| Kind
```

## Request and trust boundaries

1. The client receives a short-lived JWT from the gateway's demo-user login flow and presents it on document and query requests.
2. Gateway verifies the token, limits the subject, bounds the body, and forwards the token. Internal callers do not supply a tenant identifier.
3. Ingest verifies the token and ingestion scope, sends text to guardrail for indirect-injection scanning, then chunks, embeds, and writes vectors labelled with the JWT tenant.
4. RAG verifies the token, uses guardrail for direct-injection checking, retrieves only vectors matching that token's tenant, escapes and labels retrieved material as untrusted context, calls the configured LLM provider, then runs the result through output guardrails.
5. Cilium policies restrict the allowed in-cluster calls. The offline Kubernetes configuration uses hash embeddings and the echo provider, so no model server is required.
6. GitHub Actions produces multi-architecture images and signs immutable digests. Kyverno checks the project image path and pod hardening controls at Kubernetes admission; Argo CD reconciles Git-tracked desired state.

The host-side Ollama connection is optional and outside the Kubernetes policy boundary. Guardrail unavailability is treated as an error rather than a bypass on the RAG path.
