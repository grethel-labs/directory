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
    condition     = can(regex("^[a-z][a-z0-9-]*(\\.[a-z][a-z0-9-]*){2,}$", var.fqdn))
    error_message = "Supply the dedicated IPA server FQDN."
  }
}

variable "node" { type = string }
variable "datastore" { type = string }
variable "vm_id" { type = number }
variable "template_id" { type = number }
variable "private_bridge" { type = string }
variable "address_cidr" { type = string }
variable "gateway" { type = string }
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
