output "repository_url" {
  value = github_repository.platform.html_url
}

output "repository_clone_url" {
  value = github_repository.platform.http_clone_url
}

output "kubeconfig_path" {
  value = local.kubeconfig_path
}

output "argocd_admin_password_command" {
  value = "kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d"
}

output "grafana_admin_password_command" {
  value = "kubectl -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d"
}
