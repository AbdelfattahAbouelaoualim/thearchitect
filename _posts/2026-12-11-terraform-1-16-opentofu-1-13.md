---
title: "Terraform 1.16/1.17 vs OpenTofu 1.12/1.13: Where Infrastructure as Code Stands at the End of 2026"
layout: post
date: 2026-12-11
description: "What Terraform 1.16 and 1.17 and OpenTofu 1.12 and 1.13 shipped, where the two tools converge and diverge, how far state and modules stay compatible, and how to choose."
image: "nuage.jpg"
cover: "covers/terraform-1-16-opentofu-1-13.svg"
categories: ["DevOps", "Cloud Computing"]
---

Three years after OpenTofu forked from Terraform, the two tools still read the same HCL, talk to the same provider plugins and write state files that look alike. Their release notes, though, now describe two projects with different priorities. HashiCorp (now part of IBM) shipped Terraform 1.16 on 26 August 2026 and Terraform 1.17 on 21 October 2026. OpenTofu shipped 1.12 on 14 May 2026 and 1.13 on 30 September 2026. Lists of "new features" circulating on blogs mix up the two, and some include items that appear in neither changelog.

This post sticks to what the official release notes say. It covers what each release added, the features where the tools now behave differently (state encryption, dynamic `prevent_destroy`, ephemeral values, `import` in modules, the test framework), what stays compatible, and a decision guide for teams choosing or reconsidering.

Every claim below comes from the public changelogs, GitHub release pages and official documentation, linked at the end. The HCL examples use the `google` provider. They are illustrative and were not run against a live project. I did not benchmark either tool.

## 1. The release timeline

Both projects publish frequent patch releases. The minor releases that matter for this comparison are:

| Release | GA date | Notes |
|---|---|---|
| OpenTofu 1.12.0 | 14 May 2026 | Series supported until 1 February 2027, per the changelog |
| Terraform 1.16.0 | 26 August 2026 | Preceded by alphas from May, betas and two release candidates |
| OpenTofu 1.13.0 | 30 September 2026 | Series supported until 1 August 2027 |
| Terraform 1.17.0 | 21 October 2026 | Latest Terraform minor as of December 2026 (1.17.3, 2 December) |

As of 11 December 2026, the latest patch releases are Terraform 1.17.3 and OpenTofu 1.13.11 (30 November). If you read an article that stops at Terraform 1.16, it is one minor version behind.

The licensing difference has not changed. Terraform's repository carries the Business Source License (the licensed work is "Terraform Version 1.6.0 or later", licensor IBM). OpenTofu is licensed under MPL-2.0. For most end users who run the CLI against their own infrastructure, this matters less than for vendors that embed or host the tool, but it remains the root of the fork.

## 2. What Terraform 1.16 and 1.17 shipped

### Terraform 1.16 (August 2026)

The 1.16.0 changelog lists these new features:

- **`import` blocks inside modules.** Before 1.16, `import` blocks had to live in the root module. Module authors can now ship import blocks with the module itself.
- **A `store` block for `terraform_data`.** It can "hold ephemeral and sensitive values across plan and apply". Per the docs, `input` is write-only and can receive an ephemeral value, and the value is copied to `output` or, with `sensitive = true`, to `sensitive_output`. Note what this means: the value is persisted in state on purpose. It is a deliberate escape hatch from ephemerality, not a form of it.
- **`lifecycle { destroy = false }`**, which the docs describe as removing "a resource from state without destroying the actual infrastructure resource".
- **Planned private data for providers**, preserved across plan and apply, and **nested blocks as computed values** for providers. Both are plumbing that provider authors will use. They have no visible effect until providers adopt them.
- **Action triggers with `on_failure` modes** (`halt`, `taint`, `continue`) and new `before_destroy`/`after_destroy` events. Actions, introduced in Terraform 1.14, are provider-defined operations outside the normal create/read/update/delete model, such as invoking a function or invalidating a CDN cache.
- A pre-built binary for Linux s390x.

Smaller enhancements worth knowing: `terraform state show -json`, `terraform workspace list -json`, `terraform graph -format=mermaid`, `terraform console -scope=<module address>`, and `contains()` accepting `null`. One upgrade note matters for anyone using provisioners through a bastion: `bastion_host_key` "is now correctly applied", so check that key before upgrading.

### Terraform 1.17 (October 2026)

Terraform 1.17.0 has a short feature list:

- **Variables and locals in provider requirements**, following 1.15, which allowed them in module `source` and `version`.
- **A `-minimal-refresh` planning option**, which "will only refresh resources that have proposed changes". On large configurations this can shorten plans, at the cost of not detecting drift on untouched resources.
- **Terraform Policy is generally available.** The `-policies` flag for `plan`, `apply` and `query` no longer needs an experimental build. Query policies evaluate resources discovered by `list` blocks (the `terraform query` feature from 1.14).
- **`mock_provider` support for ephemeral resources** in `terraform test`.

The direction is visible across 1.14 to 1.17: actions, list resources and `terraform query`, policy, and Stacks (the `terraform stacks` command and HCP Terraform integration appear in several entries). Many of these features are designed to work with HCP Terraform, HashiCorp's hosted service.

## 3. What OpenTofu 1.12 and 1.13 shipped

### OpenTofu 1.12 (May 2026)

The release highlights and changelog list:

- **Dynamic `prevent_destroy`.** The argument "can now refer to other symbols in the same module, such as to the module's input variables". In Terraform, the lifecycle docs still state that "only literal values can be used because the processing happens too early for arbitrary expression evaluation".
- **`lifecycle { destroy = false }`**, which plans to remove the object from state without asking the provider to destroy it. OpenTofu shipped this three months before Terraform 1.16 shipped an argument with the same name and purpose.
- **Provider checksum improvements.** The OpenTofu Registry now serves both `zh:` and `h1:` hashes, so `tofu init` writes a lock file that works across platforms, a shared plugin cache and local mirrors without a separate `tofu providers lock`.
- **`-json-into=FILENAME`**, which writes machine-readable JSON to a file while the normal human output still goes to the terminal.
- **`import` blocks with an `identity` argument**, an object matching the resource type's identity schema, instead of only a string `id`.
- **A `language` block** for version constraints that separates OpenTofu constraints from other tools, and **`const = true` input variables** that must be compatible with static evaluation.
- Deprecation of the WinRM provisioner connection type, removed in 1.13.

### OpenTofu 1.13 (September 2026)

- **Functions that reduce unknown values during planning.** A new `convert` function, plus "various new functions named with the prefix `assume...`" that let authors tell OpenTofu what an unknown value will look like. The release blog names `assumenotnull` and `assumestringprefix`, and warns that the assumption must hold at apply time or the call fails.
- **Symbol Libraries (experimental):** reusable collections of values, functions and type aliases, importable from the same source types as modules. The changelog says it "should not be relied upon in production".
- **Built-in linting (experimental)**, enabled with a `-lint` flag on supported commands, reporting warnings.
- **State encryption key providers gained context fields:** `additional_authenticated_data` for `gcp_kms`, `encryption_context` for `aws_kms`, `associated_data` for `openbao`.
- **`tofu test` overrides support resource instances, including wildcards**, and saved plan files now include the provider schemas needed to render them.
- Windows on ARM64 is officially supported. WinRM is gone. macOS 13 is the minimum. 1.13 is the last series with official 32-bit builds.

One compatibility note: `base64gzip` now produces output that is equivalent but not byte-for-byte identical, so resources fed by it may show a diff after upgrading.

## 4. Where the two tools diverge

The table summarises the features most often cited when comparing them. The "since" columns come from each project's changelogs.

| Feature | Terraform | OpenTofu |
|---|---|---|
| Client-side state and plan encryption | Not built in. Docs: encryption "depends on your specific backend"; local state is plaintext | Since 1.7 (`encryption` block, KMS key providers) |
| `prevent_destroy` from a variable | No, literal only | Since 1.12 |
| `lifecycle { destroy = false }` | Since 1.16 | Since 1.12 |
| Ephemeral values and resources | Since 1.10; write-only attributes since 1.11 | Since 1.11, including write-only attributes |
| Persist an ephemeral value on purpose | `terraform_data` `store` block, 1.16 | No equivalent in the notes reviewed |
| `import` blocks inside child modules | Since 1.16 | Not stated in the 1.12/1.13 notes or the import docs |
| `import` with `for_each` | Since 1.7 | Since 1.7 |
| Provider-defined functions | Since 1.8 | Since 1.7 |
| Variables in module source / version | Since 1.15 | Since 1.8 (with limitations) |
| `enabled` meta-argument (0 or 1 instance) | Not in the notes reviewed | Since 1.11, inside `lifecycle` |
| Test mocks | `mock_provider`; ephemeral resources mockable since 1.17 | `mock_provider`, overrides since 1.8; instance wildcards since 1.13 |
| Policy as code in the CLI | Terraform Policy GA in 1.17 | Linting experiment in 1.13 |
| Actions, `terraform query`, Stacks | Yes (1.14+) | Not in the notes reviewed |

On `import` in modules: the OpenTofu import docs say "You can add an `import` block to any OpenTofu configuration file" and show a `to` address inside a module, but they do not say whether the block itself may be placed in a child module. I could not confirm this either way, so treat it as an open point and test it on your version.

### State encryption

This remains the clearest functional difference. OpenTofu encrypts state and plan files on the client before they reach the backend. A minimal setup with Cloud KMS, following the OpenTofu docs:

```hcl
terraform {
  encryption {
    key_provider "gcp_kms" "main" {
      kms_encryption_key = "projects/my-project/locations/global/keyRings/tofu/cryptoKeys/state"
      key_length         = 32
    }

    method "aes_gcm" "default" {
      keys = key_provider.gcp_kms.main
    }

    state {
      method = method.aes_gcm.default
    }

    plan {
      method = method.aes_gcm.default
    }
  }
}
```

Two rules from the docs prevent lock-outs. First, without an explicit `unencrypted` method as a fallback, "OpenTofu will refuse to read plain text data", so migrating an existing state needs a transition step. Second, when rotating methods: "Do not remove or modify the original encryption method until you have finished the migration." Once state is encrypted, Terraform cannot read it. Encryption is a one-way door unless you decrypt first.

With Terraform, the equivalent controls sit in the backend: GCS server-side encryption with a customer-managed key, bucket IAM, or HCP Terraform. That protects data at rest in the bucket, but anyone who can read the object reads the secrets in it. Ephemeral values and write-only attributes reduce what lands in state in both tools.

### Dynamic prevent_destroy

A common pattern is to protect production databases and allow teardown in ephemeral environments. In OpenTofu 1.12+:

```hcl
variable "protect_data" {
  type    = bool
  default = true
}

resource "google_sql_database_instance" "main" {
  name             = "orders-db"
  database_version = "POSTGRES_16"
  region           = "europe-west1"

  settings {
    edition = "ENTERPRISE" # custom tiers are valid only under ENTERPRISE
    tier    = "db-custom-2-7680"
  }

  lifecycle {
    prevent_destroy = var.protect_data
  }
}
```

In Terraform, the same module must hard-code `true` or `false`, so teams duplicate modules or rely on provider-level arguments where they exist. On `google_sql_database_instance`, the google provider offers two: `deletion_protection`, which per its docs "only protects instances from deletion within Terraform", and `settings.deletion_protection_enabled`, which enables Cloud SQL's own deletion protection "across all surfaces (API, gcloud, Cloud Console and Terraform)". Both accept variables and work the same in either tool, and the second also covers deletions made outside IaC.

### Retiring a resource without destroying it

Both tools now accept the same `lifecycle` syntax:

```hcl
resource "google_storage_bucket" "legacy_logs" {
  name     = "legacy-logs-bucket"
  location = "EU"

  lifecycle {
    destroy = false
  }
}
```

The semantics described in both changelogs are the same: removing the object from state without calling the provider's delete. Both also support `removed` blocks with `destroy = false`. Because the syntax matches, a module using it works on Terraform 1.16+ and OpenTofu 1.12+.

## 5. Compatibility: state, providers, modules

**Providers.** Both tools run the same provider plugins. `terraform init` downloads them from the Terraform Registry and `tofu init` from the OpenTofu Registry (per the migration guide), so check that every provider you use, especially private or niche ones, is available in the registry your tool uses. New provider capabilities can still diverge: Terraform 1.16's planned private data and computed nested blocks, or provider actions and list resources, only help on Terraform. A provider that relies on them degrades or is unavailable on OpenTofu.

**State.** The OpenTofu migration guide treats state as portable: back up, run `tofu init`, check that `tofu plan` shows "No changes", then apply, which "ensures OpenTofu updates the state file format if needed". Its rollback section is equally short: restore the backup, `terraform init`, `terraform plan`. The guide does not list which Terraform versions it covers. Three things break portability in practice: OpenTofu state encryption, OpenTofu writing a newer state format after apply, and Terraform-only objects such as `terraform_data` with a `store` block. Keep the pre-migration backup until you are sure you will not go back.

**Modules.** Shared modules are where divergence hurts most. Any of the following ties a module to one tool: dynamic `prevent_destroy`, `enabled`, `assume*` functions, the `language` block or symbol libraries (OpenTofu); `import` blocks inside the module, `store` blocks, actions, or variables in provider requirements (Terraform). OpenTofu supports `.tofu` files (since 1.8) that override `.tf` files with the same name, which lets a module carry OpenTofu-specific variants. Terraform simply ignores them. For a module published to both audiences, the safe subset is roughly "what both supported by mid-2026": ephemeral values, write-only attributes, provider functions, `removed` blocks, `import` with `for_each` in the root, and now `destroy = false` and `convert`.

**Convergence.** Several features now exist in both tools, sometimes with the same name: `convert` (Terraform 1.15, OpenTofu 1.13), `destroy = false` (OpenTofu 1.12, Terraform 1.16), `contains()` with `null` and a `merge()` null fix (both in recent releases), variables in module sources. The common core is not shrinking. What is growing is each tool's set of exclusives.

## 6. Decision guide

### Choose or stay on Terraform when

- You use HCP Terraform or Terraform Enterprise, or plan to use Stacks, Terraform Policy, actions or `terraform query`. These are where the 2026 releases put their effort.
- You depend on providers that adopt Terraform-only protocol features (actions, list resources).
- Your organisation has a commercial agreement with HashiCorp/IBM and the BUSL terms do not affect your use.

### Choose or move to OpenTofu when

- Client-side state encryption with your own KMS is a requirement, for example when state holds secrets that backend-level encryption alone does not satisfy your security review.
- You want an MPL-licensed tool, or you build a product or platform on top of the CLI.
- Language features such as dynamic `prevent_destroy`, `enabled`, or the `assume*` planning hints solve problems you have today.
- You run self-hosted CI or a third-party orchestration platform rather than HCP Terraform.

### When the choice matters less

If you use neither HCP Terraform features nor state encryption, write modules in the common subset and keep backends like GCS, the two tools remain largely interchangeable. In that case, pick one, pin it, and avoid running both against the same state.

### Migration checklist (Terraform to OpenTofu)

1. Pin the current Terraform version and get to a clean `terraform plan` with no changes.
2. Back up state (GCS object versioning helps) and commit the configuration.
3. Search modules for Terraform-only constructs: `import` blocks in child modules, `store` blocks, `action` blocks, variables in `required_providers`, `-minimal-refresh` in pipelines.
4. Run `tofu init` and check the lock file. Expect additional `h1:` hashes on OpenTofu 1.12+.
5. Run `tofu plan`. Stop on any unexpected change.
6. Apply once, then make a small low-risk change end to end.
7. Only after that, enable state encryption, with the `unencrypted` fallback for the transition. Remove the fallback once all states are migrated.

Going the other way (OpenTofu to Terraform) needs the reverse: decrypt state, remove OpenTofu-only syntax, and check that the state format is readable by your Terraform version.

### Open questions and limits

- Experimental features (OpenTofu symbol libraries and linting) are explicitly not for production as of December 2026.
- `-minimal-refresh` trades drift detection for speed. Pair it with periodic full refresh plans.
- Support windows differ: OpenTofu publishes explicit end-of-support dates per series (1.12 until 1 February 2027, 1.13 until 1 August 2027). Check HashiCorp's own support policy for Terraform before standardising on a version.
- Third-party "what's new" lists are often wrong. Check claims against the changelogs below before relying on them.

## Sources

- [Terraform v1.16.0 release notes (GitHub)](https://github.com/hashicorp/terraform/releases/tag/v1.16.0)
- [Terraform v1.17.0 release notes (GitHub)](https://github.com/hashicorp/terraform/releases/tag/v1.17.0)
- [Terraform releases list (GitHub)](https://github.com/hashicorp/terraform/releases)
- [Terraform CHANGELOG v1.15](https://github.com/hashicorp/terraform/blob/v1.15/CHANGELOG.md), [v1.14](https://github.com/hashicorp/terraform/blob/v1.14/CHANGELOG.md), [v1.11](https://github.com/hashicorp/terraform/blob/v1.11/CHANGELOG.md), [v1.10](https://github.com/hashicorp/terraform/blob/v1.10/CHANGELOG.md), [v1.8](https://github.com/hashicorp/terraform/blob/v1.8/CHANGELOG.md)
- [Terraform docs: lifecycle meta-argument](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Terraform docs: terraform_data resource](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Terraform docs: manage sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Terraform LICENSE (BUSL)](https://github.com/hashicorp/terraform/blob/main/LICENSE)
- [OpenTofu v1.12.0 release (GitHub)](https://github.com/opentofu/opentofu/releases/tag/v1.12.0)
- [OpenTofu v1.13.0 release (GitHub)](https://github.com/opentofu/opentofu/releases/tag/v1.13.0)
- [OpenTofu CHANGELOG v1.13](https://github.com/opentofu/opentofu/blob/v1.13/CHANGELOG.md), [v1.12](https://github.com/opentofu/opentofu/blob/v1.12/CHANGELOG.md), [v1.11](https://github.com/opentofu/opentofu/blob/v1.11/CHANGELOG.md), [v1.8](https://github.com/opentofu/opentofu/blob/v1.8/CHANGELOG.md), [v1.7](https://github.com/opentofu/opentofu/blob/v1.7/CHANGELOG.md)
- [OpenTofu blog: OpenTofu 1.13.0](https://opentofu.org/blog/opentofu-1-13-0)
- [OpenTofu blog: OpenTofu 1.12.0](https://opentofu.org/blog/opentofu-1-12-0)
- [OpenTofu docs: state and plan encryption](https://opentofu.org/docs/language/state/encryption/)
- [OpenTofu docs: import blocks](https://opentofu.org/docs/language/import/)
- [OpenTofu docs: migration guide](https://opentofu.org/docs/intro/migration/migration-guide/)
- [Google provider docs: google_sql_database_instance](https://github.com/hashicorp/terraform-provider-google/blob/main/website/docs/r/sql_database_instance.html.markdown)
- [Terraform CHANGELOG v1.7](https://github.com/hashicorp/terraform/blob/v1.7/CHANGELOG.md)
