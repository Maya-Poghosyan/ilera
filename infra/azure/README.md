# Ilera on Azure

Everything runs in subscription `ilera-subscription`, resource group `Ilera`, region
**eastus2** (resource group metadata in eastus). Azure access between services uses managed
identities; nothing holds a shared key except where noted. Inventory as of 2026-11-20.

## How a request flows

```
ileracare.app ─▶ ilera-web-prod-eastus2 ─▶ api.ileracare.app ─▶ ilera-api-prod-eastus2
                  (Next.js)                                       (FastAPI)
                                                                    │
     ┌───────────────────────┬─────────────────┬───────────────────┼──────────────────────┐
     ▼                       ▼                 ▼                   ▼                      ▼
 ilera-pg (Postgres,   ilera-agent-       ilera-resource       ilerastorage        ilera-email-bus
 private endpoint)     orchestration      (gpt-5-mini,         (forms, guides)     ─▶ ilera-email-worker-prod
                       (eligibility       embeddings)                                  (Outlook scanning)
                       pipeline)
```

## Resources

### Apps and compute
| Resource | Purpose |
|---|---|
| `ilera-prod-cae-eastus2` | Container Apps environment (VNet-integrated, subnet `ilera-apps`) hosting everything below |
| `ilera-web-prod-eastus2` | Web app (Next.js) at **ileracare.app**; proxies `/api` to the API |
| `ilera-api-prod-eastus2` | API (FastAPI) at **api.ileracare.app**: intake, accounts, records, forms, eligibility status, email webhooks, document reading |
| `ilera-email-worker-prod` | Reads queued Outlook messages and turns appointments into calendar suggestions |
| `ilera-email-maint-prod` (job, hourly) | Renews Microsoft Graph subscriptions, recovers missed mail, prunes orphans |
| `ilera-purge-unclaimed` (job, daily 10:00 UTC) | Deletes anonymous intakes no account claimed within 5 days (household data with no owner) |
| `ilera-rag-ingest` (job, on demand) | Embeds `backend/data/knowledge` into the search index; started by the RAG ingest workflow on merges |
| `ilera-agent-orchestration` + `ASP-Ilera-3782` | Azure Functions (Flex Consumption, subnet `ilera-functions`): the Durable eligibility pipeline — gates, per-program specialist agents, synthesis |
| `caff3fa0d6e7acr` | Container registry (Basic) for the API, web, worker and ingest images |
| `ilera-email-worker-id` | User-assigned identity shared by the worker and maintenance job |

### Data
| Resource | Purpose |
|---|---|
| `ilera-pg` | PostgreSQL 16 (Burstable B1ms, 32 GB, pgvector). Every record the app keeps plus the RAG index (`rag_chunks`). Public access disabled; reached through `ilera-pg-endpoint` |
| `ilerastorage` | Blob storage: `forms` (government PDF templates), `reference-guides` (public guides), private `application-uploads` (encrypted checklist documents), plus the Functions app's packages, hosts and task-hub containers |
| `ileratfstate` | Terraform remote state (`tfstate` container) |
| `ilera-email-01a341d5` | Key Vault (RBAC, purge protection): Microsoft OAuth client secret and the mailbox-token encryption key |

### AI
| Resource | Purpose |
|---|---|
| `ilera-resource` | Azure OpenAI for eligibility research and email extraction: `gpt-5-mini` and `text-embedding-3-small` |
| `ilera-documents-openai` | Dedicated Azure OpenAI for reading uploaded intake documents (`gpt-5-mini`, US data zone). Managed identity only |

### Messaging and email
| Resource | Purpose |
|---|---|
| `ilera-email-bus` | Service Bus (Standard), queue `email.scan`: the API publishes Graph notifications, the worker consumes them |
| `ilera-comms` + `ilera-email` (domain `ileracare.app`) | Azure Communication Services: verification links and login codes (connection string held by the API) |

### Networking
| Resource | Purpose |
|---|---|
| `ilera-vnet` | 10.84.0.0/22 — subnets `ilera-apps`, `ilera-functions`, `ilera-private-endpoints` |
| `ilera-pg-endpoint` + `privatelink.postgres.database.azure.com` | Private endpoint and DNS zone so apps reach Postgres inside the VNet |
| `ME_ilera-prod-cae-eastus2_Ilera_eastus2` (group) | Load balancer and public IP managed by the Container Apps environment — do not edit |
| `NetworkWatcherRG` (group) | Created automatically by Azure |

### Monitoring
| Resource | Purpose |
|---|---|
| `workspace-leraWmgA` | Container Apps logs (API, web, worker, jobs) |
| `ilera-durable-insights` (+ its managed workspace) | Application Insights for the Functions pipeline |
| `ilera-email-logs` | HIPAA audit trail (730 days): Key Vault and `ilera-documents-openai` audit events, Functions logs |
| `workspace-leraBjB5`, `ilera-resource-logs`, `ilera-resource-appinsights` | Currently receive no data |
| Application Insights Smart Detection | Alert action group created by Azure |

## Managing it

- **Terraform:** `oauth/` (Key Vault, API identity roles, audit logging, `ilera-documents-openai`)
  and `scanning/` (Service Bus, worker, maintenance and purge jobs); state in `ileratfstate`.
- **Infra changes:** a merge touching `infra/azure/**` plans `oauth/` and applies it after
  approval on the `infra-production` environment; `scanning/` applies from a manual run.
- **Entra app registration:** managed in the Entra portal.
- **Deploys:** each push to `main` builds the API, web app, Functions and email worker and rolls
  them forward.
- **Jobs:** every job running the API image (maintenance, purge, RAG ingest, any new one) moves
  to the API's build on each deploy; Terraform leaves those images to the deploy.
- **API settings:** set on the `ilera-api-prod-eastus2` container app.
- **Key Vault:** purge protection on; rotating the encryption key means re-encrypting stored
  tokens first.
- **HIPAA:** the Microsoft BAA covers these services. Confirm the abuse-monitoring opt-out flag on
  `ilera-resource` and request it for `ilera-documents-openai`.

### Application checklist uploads

Apply the reviewed `oauth/uploads.tf` plan before rolling out the API and web images.
The API uses `UPLOADS_BLOB_ACCOUNT_URL=https://ilerastorage.blob.core.windows.net` and its
system-assigned identity. The new contributor grant is scoped to `application-uploads`.
The dedicated Key Vault secret
`ilera-application-uploads-key` wraps a separate random key for each file. Keep old key
versions available until all files they protect have expired.

Use `application-uploads/<uuid>` for encrypted files. Keep names, program names and
account identifiers out of blob paths. The existing `forms/<agency>/` and
`reference-guides/<jurisdiction>/` paths stay unchanged. The storage management policy
is account-wide. Preserve any other rules if added outside Terraform before applying.
Its only new rule matches `application-uploads/` including the trailing slash.
Access expires after 90 days. The daily purge removes expired database rows and Azure
lifecycle removes expired ciphertext, including orphaned blobs. Explicit removal or
replacement drops the wrapped key immediately and requests blob deletion.

Verify a synthetic upload, preview, replacement and deletion using two browser sessions
on the same account. Check access from another account is denied. Old browser files
must be imported on the original site and browser via **Move documents to my account**.
