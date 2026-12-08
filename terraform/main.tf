terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

provider "azurerm" {
  features {}
}

resource "azurerm_resource_group" "medskab" {
  name     = "medskab-rg"
  location = "swedencentral"
}

resource "azurerm_virtual_network" "medskab" {
  name                = "medskab-vnet"
  address_space       = ["10.0.0.0/16"]
  location            = azurerm_resource_group.medskab.location
  resource_group_name = azurerm_resource_group.medskab.name
}

resource "azurerm_subnet" "medskab" {
  name                 = "medskab-subnet"
  resource_group_name  = azurerm_resource_group.medskab.name
  virtual_network_name = azurerm_virtual_network.medskab.name
  address_prefixes     = ["10.0.1.0/24"]
}

resource "azurerm_network_security_group" "medskab" {
  name                = "medskab-nsg"
  location            = azurerm_resource_group.medskab.location
  resource_group_name = azurerm_resource_group.medskab.name

  security_rule {
    name                       = "Allow-HTTP-Inbound"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "80"
    source_address_prefixes    = var.admin_ssh_ips
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Allow-HTTPS-AdminOnly"
    priority                   = 105
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "443"
    source_address_prefixes    = var.admin_ssh_ips
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Allow-SSH-AdminOnly"
    priority                   = 110
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefixes    = var.admin_ssh_ips
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Allow-MQTT-TLS-Inbound"
    priority                   = 120
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "8883"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }
}

resource "azurerm_public_ip" "medskab" {
  name                = "medskab-public-ip"
  location            = azurerm_resource_group.medskab.location
  resource_group_name = azurerm_resource_group.medskab.name
  allocation_method   = "Static"
  sku                 = "Standard"
  domain_name_label   = var.dns_label
}

resource "azurerm_network_interface" "medskab" {
  name                = "medskab-nic"
  location            = azurerm_resource_group.medskab.location
  resource_group_name = azurerm_resource_group.medskab.name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.medskab.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.medskab.id
  }
}

resource "azurerm_network_interface_security_group_association" "medskab" {
  network_interface_id      = azurerm_network_interface.medskab.id
  network_security_group_id = azurerm_network_security_group.medskab.id
}

resource "azurerm_linux_virtual_machine" "medskab" {
  name                = "medskab-vm"
  resource_group_name = azurerm_resource_group.medskab.name
  location            = azurerm_resource_group.medskab.location
  size                = var.vm_size
  admin_username      = "medskabadmin"


  network_interface_ids = [
    azurerm_network_interface.medskab.id,
  ]

  disable_password_authentication = true
  custom_data                     = base64encode(local.cloud_init)

  admin_ssh_key {
    username   = "medskabadmin"
    public_key = var.ssh_public_key
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Standard_LRS"
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = "latest"
  }

  lifecycle {
    ignore_changes = [custom_data]
  }
}



output "public_ip" {
  value = azurerm_public_ip.medskab.ip_address
}

output "fqdn" {
  value = azurerm_public_ip.medskab.fqdn
}

locals {
  cloud_init = templatefile("${path.module}/cloud-init.tftpl", {
    env_b64          = base64encode(file("${var.secrets_dir}/.env"))
    passwordfile_b64 = base64encode(file("${var.secrets_dir}/passwordfile"))
    ca_crt_b64       = base64encode(file("${var.secrets_dir}/ca.crt"))
    server_crt_b64   = base64encode(file("${var.secrets_dir}/server.crt"))
    server_key_b64   = base64encode(file("${var.secrets_dir}/server.key"))
    htpasswd_b64     = base64encode(file("${var.secrets_dir}/htpasswd"))
  })
}
