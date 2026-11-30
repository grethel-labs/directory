variable "endpoint" {
  type = string
  validation {
    condition     = can(regex("^https://[a-zA-Z0-9.-]+(:[0-9]+)?/?$", var.endpoint))
    error_message = "Supply a certificate-verified Proxmox HTTPS origin."
  }
}

variable "fqdn" {
  type = string
  validation {
    condition = (
      length(var.fqdn) <= 253 &&
      can(regex("^[a-z]([a-z0-9-]{0,61}[a-z0-9])?(\\.[a-z]([a-z0-9-]{0,61}[a-z0-9])?){2,}$", var.fqdn)) &&
      anytrue([for suffix in [".test", ".internal", ".home.arpa"] : endswith(var.fqdn, suffix)])
    )
    error_message = "Supply the dedicated IPA server FQDN under .test, .internal or .home.arpa."
  }
}

variable "node" { type = string }
variable "datastore" { type = string }
variable "vm_id" { type = number }
variable "template_id" { type = number }
variable "private_bridge" { type = string }
variable "private_vlan_id" {
  description = "Access VLAN tag on the selected VLAN-aware bridge. Omit for a dedicated untagged bridge."
  type        = number
  default     = null
  validation {
    condition     = var.private_vlan_id == null ? true : var.private_vlan_id >= 1 && var.private_vlan_id <= 4094 && floor(var.private_vlan_id) == var.private_vlan_id
    error_message = "Use an integer VLAN ID from 1 to 4094, or omit it for an untagged bridge."
  }
}
variable "address_cidr" {
  type = string
  validation {
    condition = try(
      can(regex("/(8|16|24)$", var.address_cidr)) &&
      split("/", var.address_cidr)[0] == cidrhost("${split("/", var.address_cidr)[0]}/32", 0) &&
      !contains([cidrhost(var.address_cidr, 0), cidrhost(var.address_cidr, -1)], split("/", var.address_cidr)[0]) &&
      anytrue([
        for block in ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"] :
        cidrcontains(block, cidrhost(var.address_cidr, 0)) &&
        cidrcontains(block, cidrhost(var.address_cidr, -1))
      ]), false
    )
    error_message = "Supply a static private IPv4 guest address with an octet-boundary prefix."
  }
}

variable "gateway" {
  type = string
  validation {
    condition = try(
      var.gateway == cidrhost("${var.gateway}/32", 0) &&
      cidrcontains(var.address_cidr, var.gateway) &&
      !contains([split("/", var.address_cidr)[0], cidrhost(var.address_cidr, 0), cidrhost(var.address_cidr, -1)], var.gateway),
      false
    )
    error_message = "Supply a distinct usable IPv4 gateway on the declared guest subnet."
  }
}
variable "bootstrap_dns" { type = list(string) }
variable "ssh_user" { type = string }
variable "ssh_public_key_file" { type = string }

variable "sources" {
  type = object({
    management = set(string)
    ipa_client = set(string)
    ldaps      = set(string)
    dns        = set(string)
  })
  validation {
    condition = length(var.sources.management) > 0 && alltrue([
      for cidr in setunion(var.sources.management, var.sources.ipa_client, var.sources.ldaps, var.sources.dns) :
      can(regex("^(10\\.|192\\.168\\.|172\\.(1[6-9]|2[0-9]|3[01])\\.)", cidr)) && can(cidrhost(cidr, 0)) && endswith(cidr, "/32")
    ])
    error_message = "Use explicit private IPv4 /32 sources and include a management host."
  }
}

variable "vm_resources" {
  description = "Resources for the dedicated single-node IPA virtual machine."
  type = object({
    cores          = optional(number, 2)
    memory_mib     = optional(number, 4096)
    disk_gib       = optional(number, 40)
    boot_interface = optional(string, "scsi0")
    discard        = optional(string, "off")
  })
  default = {}

  validation {
    condition = (
      var.vm_resources.cores >= 2 && floor(var.vm_resources.cores) == var.vm_resources.cores &&
      var.vm_resources.memory_mib >= 4096 && floor(var.vm_resources.memory_mib) == var.vm_resources.memory_mib &&
      var.vm_resources.disk_gib >= 16 && floor(var.vm_resources.disk_gib) == var.vm_resources.disk_gib &&
      can(regex("^(scsi|virtio)[0-9]+$", var.vm_resources.boot_interface)) &&
      contains(["on", "off"], var.vm_resources.discard)
    )
    error_message = "Set whole VM resources of at least 2 cores, 4096 MiB and 16 GiB and match the template boot disk."
  }
}
