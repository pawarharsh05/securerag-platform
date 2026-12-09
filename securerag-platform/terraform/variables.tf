variable "github_owner" {
  type        = string
  description = "Your GitHub username (exact case)"
}

variable "repository_name" {
  type        = string
  description = "Name of the GitHub repository to manage"
  default     = "securerag-platform"
}

variable "enable_branch_protection" {
  type        = bool
  description = "Enable branch protection on main. Set to true only after the first push."
  default     = false
}

variable "cilium_chart_version" {
  type        = string
  description = "Cilium Helm chart version. Pin it for reproducible builds."
  default     = null
}

variable "argocd_chart_version" {
  type        = string
  description = "Argo CD Helm chart version (argo-cd). Pin it for reproducible builds."
  default     = null
}

variable "manage_github" {
  type        = bool
  description = "Let Terraform manage the GitHub repository settings. Leave false if you created the repository by hand."
  default     = false
}
