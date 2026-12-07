variable "admin_ssh_ips" {
  description = "IP addresses (CIDR) allowed to SSH into the VM. Set the real values in terraform.tfvars, which is git-ignored."
  type        = list(string)
}

variable "ssh_public_key" {
  description = "Public SSH key (indhold af id_ed25519.pub) til VM-brugeren."
  type        = string
}

variable "vm_size" {
  description = "Azure VM-størrelse."
  type        = string
  default     = "Standard_B2s_v2"
}

variable "dns_label" {
  description = "Label med små bogstaver til den offentlige IP (<label>.<region>.cloudapp.azure.com)."
  type        = string
}

variable "secrets_dir" {
  description = "Mappe uden for git med .env, passwordfile, htpasswd, ca.crt, server.crt og server.key."
  type        = string
}
