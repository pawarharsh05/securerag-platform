# Secrets are generated here and written straight to the cluster, so they never live in Git.
# They do end up in the (git-ignored) Terraform state: protect that file, or use a remote
# encrypted backend, a secret manager or Sealed Secrets in a real deployment.

resource "random_password" "jwt_secret" {
  length  = 48
  special = false
}

resource "random_password" "canary" {
  length  = 24
  special = false
}

resource "random_password" "alice" {
  length  = 20
  special = false
}

resource "random_password" "bob" {
  length  = 20
  special = false
}

resource "random_password" "grafana_admin" {
  length  = 24
  special = false
}

resource "kubectl_manifest" "ns_securerag" {
  depends_on = [helm_release.cilium]

  yaml_body = yamlencode({
    apiVersion = "v1"
    kind       = "Namespace"
    metadata = {
      name = "securerag"
      labels = {
        "pod-security.kubernetes.io/enforce" = "baseline"
        "pod-security.kubernetes.io/warn"    = "restricted"
      }
    }
  })
}

resource "kubectl_manifest" "secret_securerag" {
  depends_on = [kubectl_manifest.ns_securerag]

  yaml_body = yamlencode({
    apiVersion = "v1"
    kind       = "Secret"
    metadata   = { name = "securerag-secrets", namespace = "securerag" }
    type       = "Opaque"
    stringData = {
      "jwt-secret" = random_password.jwt_secret.result
      "canary"     = "CANARY-${random_password.canary.result}"
      "demo-users" = "alice:${random_password.alice.result}:tenant-a:ingest+query,bob:${random_password.bob.result}:tenant-b:ingest+query"
    }
  })
}

resource "kubectl_manifest" "ns_monitoring" {
  depends_on = [helm_release.cilium]

  yaml_body = yamlencode({
    apiVersion = "v1"
    kind       = "Namespace"
    metadata   = { name = "monitoring" }
  })
}

resource "kubectl_manifest" "secret_grafana" {
  depends_on = [kubectl_manifest.ns_monitoring]

  yaml_body = yamlencode({
    apiVersion = "v1"
    kind       = "Secret"
    metadata   = { name = "grafana-admin", namespace = "monitoring" }
    type       = "Opaque"
    stringData = {
      "admin-user"     = "admin"
      "admin-password" = random_password.grafana_admin.result
    }
  })
}
