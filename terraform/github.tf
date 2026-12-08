resource "github_repository" "platform" {
  name        = var.repository_name
  description = "Multi-tenant RAG platform: microservices, GitOps, signed images, zero-trust networking"
  visibility  = "public"

  # The first push comes from your local project, so no initial commit here.
  auto_init              = false
  delete_branch_on_merge = true

  security_and_analysis {
    secret_scanning {
      status = "enabled"
    }
    secret_scanning_push_protection {
      status = "enabled"
    }
  }
}

resource "github_repository_vulnerability_alerts" "this" {
  repository = github_repository.platform.name
  enabled    = true
}

# Allow only selected actions and require every action to be pinned to a commit SHA.
resource "github_actions_repository_permissions" "this" {
  repository           = github_repository.platform.name
  allowed_actions      = "selected"
  sha_pinning_required = true

  allowed_actions_config {
    github_owned_allowed = true
    patterns_allowed = [
      "docker/*",
      "sigstore/cosign-installer@*",
      "anchore/sbom-action@*",
      "anchore/sbom-action/*",
      "gitleaks/gitleaks-action@*",
      "aquasecurity/trivy-action@*",
      "aquasecurity/setup-trivy@*",
    ]
  }
}

# Enable after the first push (needs the main branch to exist).
resource "github_branch_protection" "main" {
  count = var.enable_branch_protection ? 1 : 0

  repository_id = github_repository.platform.node_id
  pattern       = "main"

  required_status_checks {
    strict = true
    contexts = [
      "tests",
      "secrets-scan",
      "helm-lint",
      "terraform-scan",
      "build (gateway)",
      "build (guardrail)",
      "build (ingest)",
      "build (rag)",
    ]
  }

  required_pull_request_reviews {
    required_approving_review_count = 0 # solo project: no approvals needed, PR still required
  }

  enforce_admins = false
}
