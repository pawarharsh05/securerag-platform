# The default CNI is disabled because Cilium replaces it. kind's default CNI does
# not enforce NetworkPolicy, so without this the policies would be decoration only.
resource "kind_cluster" "this" {
  name            = "securerag"
  kubeconfig_path = local.kubeconfig_path

  # Nodes stay NotReady until Cilium is installed, so do not wait here.
  wait_for_ready = false

  kind_config {
    kind        = "Cluster"
    api_version = "kind.x-k8s.io/v1alpha4"

    networking {
      disable_default_cni = true
    }

    node {
      role = "control-plane"
    }
  }
}
