# Existing account shared with forms, reference-guides and Functions. Only this
# private container is in scope for upload access and expiration.
locals {
  uploads_account_id = "/subscriptions/${var.subscription_id}/resourceGroups/${var.resource_group}/providers/Microsoft.Storage/storageAccounts/ilerastorage"
}

# Use the management plane so Terraform never needs a storage account key.
resource "azapi_resource" "application_uploads" {
  type      = "Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01"
  name      = "application-uploads"
  parent_id = "${local.uploads_account_id}/blobServices/default"
  body = {
    properties = { publicAccess = "None" }
  }
}

resource "azurerm_role_assignment" "application_uploads" {
  scope                = azapi_resource.application_uploads.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azapi_resource.api_identity.output.identity.principalId
}

resource "azurerm_storage_management_policy" "application_uploads" {
  storage_account_id = local.uploads_account_id
  rule {
    name    = "expire-application-uploads"
    enabled = true
    filters {
      prefix_match = ["application-uploads/"]
      blob_types   = ["blockBlob"]
    }
    actions {
      base_blob {
        delete_after_days_since_modification_greater_than = 90
      }
    }
  }
}

# Keep document encryption independent of SSNs and mailbox credentials.
resource "random_bytes" "uploads_key" {
  length = 32
}

resource "azurerm_key_vault_secret" "uploads_key" {
  name         = "ilera-application-uploads-key"
  value        = replace(replace(random_bytes.uploads_key.base64, "+", "-"), "/", "_")
  key_vault_id = azurerm_key_vault.email.id
  content_type = "fernet-key"
  tags         = var.tags
  lifecycle {
    ignore_changes = [value]
  }
  depends_on = [azurerm_role_assignment.operator_secrets_officer]
}
