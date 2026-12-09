# stacks

One root per cloud (`aws/`, `gcp/`, `azure/`). Each reads its bootstrap layer's outputs through `terraform_remote_state` and calls `modules/<cloud>`. State is kept apart from bootstrap, in the same store. Nothing here yet.

Governed by [0002](../docs/adr/0002-follow-the-multi-cloud-structure.md). Pattern: `../multi-cloud/stacks/`.
