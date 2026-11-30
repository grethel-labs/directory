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

run "routed_workstation_on_private_vlan" {
  command = plan
  variables {
    private_bridge  = "vmbr0"
    private_vlan_id = 20
    sources = {
      management = ["10.20.30.5/32"]
      ipa_client = ["10.20.70.14/32"]
      ldaps      = ["10.20.30.11/32"]
      dns        = ["10.20.30.11/32"]
    }
  }

  assert {
    condition     = proxmox_virtual_environment_vm.ipa.network_device[0].bridge == "vmbr0" && proxmox_virtual_environment_vm.ipa.network_device[0].vlan_id == 20
    error_message = "The planned VM must use the declared access VLAN on the private bridge."
  }

  assert {
    condition     = toset([for rule in proxmox_virtual_environment_firewall_rules.ipa.rule : "${rule.proto}/${rule.dport}" if rule.source == "10.20.70.14/32"]) == toset(["tcp/53", "udp/53", "tcp/80", "tcp/88", "udp/88", "tcp/389", "tcp/443", "tcp/464", "udp/464"])
    error_message = "The routed workstation must receive only the declared IPA client ports."
  }
}

run "reject_out_of_range_vlan" {
  command = plan
  variables {
    private_vlan_id = 4095
  }
  expect_failures = [var.private_vlan_id]
}

run "reject_unverified_public_name" {
  command = plan
  variables {
    fqdn = "ipa.example.net"
  }
  expect_failures = [var.fqdn]
}

run "reject_network_address_as_guest" {
  command = plan
  variables {
    address_cidr = "10.20.30.0/24"
  }
  expect_failures = [var.address_cidr]
}

run "reject_broadcast_gateway" {
  command = plan
  variables {
    gateway = "10.20.30.255"
  }
  expect_failures = [var.gateway]
}
