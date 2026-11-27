mock_provider "proxmox" {}

variables {
  endpoint            = "https://pve.lab.test:8006/"
  fqdn                = "ipa01.ipa.lab.test"
  node                = "fixture"
  datastore           = "fixture-only"
  vm_id               = 210
  template_id         = 9009
  private_bridge      = "vmbr1"
  address_cidr        = "10.20.30.10/24"
  gateway             = "10.20.30.1"
  bootstrap_dns       = ["10.20.30.1"]
  ssh_user            = "rocky"
  ssh_public_key_file = "tests/fixture.pub"
  sources = {
    management = ["10.20.30.5/32"]
    ipa_client = ["10.20.30.21/32"]
    ldaps      = ["10.20.30.11/32"]
    dns        = ["10.20.30.1/32"]
  }
}

run "private_vm" {
  command = plan

  assert {
    condition     = proxmox_virtual_environment_vm.ipa.cpu[0].cores == 2 && proxmox_virtual_environment_vm.ipa.memory[0].dedicated == 4096
    error_message = "VM resources did not match the profile."
  }

  assert {
    condition     = proxmox_virtual_environment_vm.ipa.disk[0].size == 40 && proxmox_virtual_environment_vm.ipa.network_device[0].firewall
    error_message = "The planned boot disk or VM firewall was omitted."
  }

  assert {
    condition     = proxmox_virtual_environment_firewall_options.ipa.input_policy == "DROP"
    error_message = "The VM must deny other ingress."
  }

  assert {
    condition     = [for rule in proxmox_virtual_environment_firewall_rules.ipa.rule : rule.source if rule.dport == "636"] == ["10.20.30.11/32"]
    error_message = "LDAPS must be restricted to the declared identity source."
  }
}

run "reject_public_vm" {
  command = plan
  variables {
    address_cidr = "203.0.113.10/24"
    gateway      = "203.0.113.1"
  }
  expect_failures = [var.address_cidr]
}
