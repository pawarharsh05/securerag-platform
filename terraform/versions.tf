terraform {
  required_version = ">= 1.6"

  required_providers {
    github  = { source = "integrations/github", version = "~> 6.0" }
    kind    = { source = "tehcyx/kind", version = "~> 0.6" }
    helm    = { source = "hashicorp/helm", version = "~> 2.12" }
    kubectl = { source = "alekc/kubectl", version = "~> 2.0" }
    random  = { source = "hashicorp/random", version = "~> 3.6" }
  }
}

locals {
  repo_url = "https://github.com/${var.github_owner}/${var.repository_name}.git"

  # A fixed path keeps the provider configuration known at plan time.
  kubeconfig_path = "${path.module}/kubeconfig"
}

provider "github" {
  owner = var.github_owner
  # Token comes from the GITHUB_TOKEN environment variable (never hardcode it).
}

provider "helm" {
  kubernetes {
    config_path = local.kubeconfig_path
  }
}

provider "kubectl" {
  config_path = local.kubeconfig_path
}
