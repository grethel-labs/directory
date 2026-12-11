terraform {
  required_version = "= 1.13.10"

  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "= 0.124.0"
    }
  }
}

provider "proxmox" {
  endpoint = var.endpoint
  insecure = false
}

resource "proxmox_virtual_environment_vm" "ipa" {
  name      = var.fqdn
  node_name = var.node
  vm_id     = var.vm_id
  started   = true
  on_boot   = true

  clone {
    datastore_id = var.datastore
    vm_id        = var.template_id
    full         = true
  }

  cpu {
    cores = var.vm_resources.cores
    type  = "host"
  }

  memory {
    dedicated = var.vm_resources.memory_mib
  }

  disk {
    datastore_id = var.datastore
    interface    = var.vm_resources.boot_interface
    size         = var.vm_resources.disk_gib
    discard      = var.vm_resources.discard
  }

  network_device {
    bridge   = var.private_bridge
    vlan_id  = var.private_vlan_id
    firewall = true
  }

  initialization {
    datastore_id = var.datastore
    ip_config {
      ipv4 {
        address = var.address_cidr
        gateway = var.gateway
      }
    }
    dns {
      servers = var.bootstrap_dns
    }
    user_account {
      username = var.ssh_user
      keys     = [trimspace(file(var.ssh_public_key_file))]
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}
