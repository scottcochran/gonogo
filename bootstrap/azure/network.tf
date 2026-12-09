# The cluster network. Nodes have private addresses only and reach the
# internet through a NAT gateway with one static public IP, so every outbound
# connection leaves from one fixed address. The other clouds' Kafka allowlists
# name that address (ADR 0007). Pods use an overlay range and leave through
# the same NAT.
#
# A Standard NAT gateway lives in one zone. Like AWS's single NAT gateway,
# losing that zone stops outbound traffic until the zone returns.

resource "azurerm_virtual_network" "this" {
  name                = var.name
  resource_group_name = local.rg
  location            = local.location
  address_space       = [var.vnet_cidr]

  tags = local.tags
}

resource "azurerm_subnet" "nodes" {
  name                 = "${var.name}-nodes"
  resource_group_name  = local.rg
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = [var.nodes_cidr]

  # Outbound goes through the NAT gateway only, never the platform's
  # default outbound address.
  default_outbound_access_enabled = false
}

resource "azurerm_public_ip" "egress" {
  name                = "${var.name}-egress"
  resource_group_name = local.rg
  location            = local.location
  allocation_method   = "Static"
  sku                 = "Standard"

  tags = local.tags

  # Releasing it would change the address every allowlist names.
  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_nat_gateway" "this" {
  name                = var.name
  resource_group_name = local.rg
  location            = local.location
  sku_name            = "Standard"

  # Azure's default is 4 minutes. Kafka clients keep idle connections for up
  # to 9 minutes (connections.max.idle.ms), and a NAT that forgets a flow
  # first breaks it silently.
  idle_timeout_in_minutes = 10

  tags = local.tags
}

resource "azurerm_nat_gateway_public_ip_association" "this" {
  nat_gateway_id       = azurerm_nat_gateway.this.id
  public_ip_address_id = azurerm_public_ip.egress.id
}

resource "azurerm_subnet_nat_gateway_association" "nodes" {
  subnet_id      = azurerm_subnet.nodes.id
  nat_gateway_id = azurerm_nat_gateway.this.id
}
