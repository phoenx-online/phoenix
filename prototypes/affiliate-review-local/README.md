# PHOENIX affiliate automation — synthetic n8n pilot

Review-only first step toward the existing affiliate workflows. The JSON is an inactive, manual-trigger workflow containing one deterministic code node with eight fictional fixtures. No sheet ID, real creator handle, real SKU, sample terms, account, network node, API, scheduler, credential or client record is present. All positive outcomes are only human-review candidates. Never treat this as authorizing the shipment, payment, publication or customer contact.

Run the checked-in code-node logic offline:
 
    node test_affiliate_review.cjs

Result in local Node: 8 synthetic rows, one review candidate, seven holds; duplicate ID, missing metrics, insufficient synthetic threshold, stock, approvals, and rights checks. No real writes/dispatch/messages/spend. Thresholds are arbitrary synthetic fixture constants, not an adopted policy.

Next on verified Server 2, after license/capacity/runner checks: import as inactive, inspect every node, manually run using fixtures only, verify the actual n8n output is identical to the Node test. No production connection. n8n runtime/import NOT_RUN here. Reference: https://docs.n8n.io/workflows/export-import/ and https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.code/.

Future brand-specific adapter should read authorized data from a minimal, scoped evidence export and reuse existing canonical tracker IDs and approvals, never duplicate the spreadsheet or write across product boundaries. Actual thresholds, consent, merchant evidence and stock authority must be loaded from a separately approved policy; a model must never decide shipment or business records. A real value, missing value and reported-but-unverified evidence are distinct. Keep outbound action nodes absent until a later, separately reviewed graph with owner authorization, durable deduplication, source reconciliation, tenant tests, and operator release gate. No license or purchase decision is made here.
