# Bootstrap layer: only what Argo CD needs to take over. Everything else is GitOps.

resource "helm_release" "cilium" {
  name       = "cilium"
  repository = "https://helm.cilium.io"
  chart      = "cilium"
  namespace  = "kube-system"
  version    = var.cilium_chart_version
  wait       = true
  timeout    = 900

  set {
    name  = "ipam.mode"
    value = "kubernetes"
  }

  set {
    name  = "operator.replicas"
    value = "1"
  }

  depends_on = [kind_cluster.this]
}

resource "helm_release" "argocd" {
  name             = "argocd"
  repository       = "https://argoproj.github.io/argo-helm"
  chart            = "argo-cd"
  namespace        = "argocd"
  create_namespace = true
  version          = var.argocd_chart_version
  wait             = true
  timeout          = 900

  # Lite install for small machines: these components are not needed for this project.
  set {
    name  = "dex.enabled"
    value = "false"
  }

  set {
    name  = "notifications.enabled"
    value = "false"
  }

  set {
    name  = "applicationSet.enabled"
    value = "false"
  }

  depends_on = [helm_release.cilium]
}

# Root application ("app of apps"): Argo CD reads gitops/apps from Git and deploys the rest.
resource "kubectl_manifest" "root_app" {
  depends_on = [helm_release.argocd]

  yaml_body = yamlencode({
    apiVersion = "argoproj.io/v1alpha1"
    kind       = "Application"
    metadata   = { name = "root", namespace = "argocd" }
    spec = {
      project = "default"
      source = {
        repoURL        = local.repo_url
        targetRevision = "main"
        path           = "gitops/apps"
      }
      destination = { server = "https://kubernetes.default.svc", namespace = "argocd" }
      syncPolicy = {
        automated = { prune = true, selfHeal = true }
        retry     = { limit = 10, backoff = { duration = "10s", factor = 2, maxDuration = "3m" } }
      }
    }
  })
}
