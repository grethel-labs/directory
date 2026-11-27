locals {
  ingress = {
    management = { tcp = ["22"], udp = [] }
    ipa_client = { tcp = ["53", "80", "88", "389", "443", "464"], udp = ["53", "88", "464"] }
    ldaps      = { tcp = ["636"], udp = [] }
    dns        = { tcp = ["53"], udp = ["53"] }
  }
  inbound_rules = flatten([
    for role, settings in local.ingress : [
      for protocol in ["tcp", "udp"] : [
        for source in sort(tolist(var.sources[role])) : [
          for port in settings[protocol] : { role = role, protocol = protocol, source = source, port = port }
        ]
      ]
    ]
  ])
}

resource "proxmox_virtual_environment_firewall_rules" "ipa" {
  node_name = proxmox_virtual_environment_vm.ipa.node_name
  vm_id     = proxmox_virtual_environment_vm.ipa.vm_id

  dynamic "rule" {
    for_each = local.inbound_rules
    content {
      type    = "in"
      action  = "ACCEPT"
      enabled = true
      proto   = rule.value.protocol
      source  = rule.value.source
      dport   = rule.value.port
      comment = "directory ${rule.value.role}"
    }
  }
}

resource "proxmox_virtual_environment_firewall_options" "ipa" {
  node_name     = proxmox_virtual_environment_vm.ipa.node_name
  vm_id         = proxmox_virtual_environment_vm.ipa.vm_id
  enabled       = true
  input_policy  = "DROP"
  output_policy = "ACCEPT"
  depends_on    = [proxmox_virtual_environment_firewall_rules.ipa]
}
