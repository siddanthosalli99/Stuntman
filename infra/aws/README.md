# Real AWS

Terraform for what GitHub Actions needs on AWS. It is applied by hand, once. The deploy itself is [deploy.yml](../../.github/workflows/deploy.yml).

| Part | Why |
|---|---|
| Private S3 bucket | The state with native locking, versioned and encrypted. Plans for a day. The audit record |
| GitHub as identity provider | GitHub Actions signs in with a short-lived token. No key is stored anywhere |
| Role `stuntman-ci-plan` | Reads our resources and the state. Only the `main` branch gets it |
| Role `stuntman-ci-apply` | Changes only `stuntman-orders-live` resources. Only the approved `production` environment gets it. It can't delete the table or the bucket |
| Policy `stuntman-orders-boundary` | The most that the app's own roles can ever do. The apply role can't create a role without it |

An AWS account can have GitHub as identity provider only once. If another project in the account adds it too, one of them must read the existing one.

## Set it up

Signed in to AWS and GitHub, in this folder. No account ID or bucket name goes into Git.

```bash
eval "$(aws configure export-credentials --format env)"
export TF_VAR_account_id=$(aws sts get-caller-identity --query Account --output text)
export TF_VAR_state_bucket=stuntman-state-$(openssl rand -hex 4)
terraform init && terraform apply                      # the state is a local file at first
printf 'terraform {\n  backend "s3" {}\n}\n' >backend.tf    # git-ignored
terraform init -migrate-state -backend-config=bucket=$TF_VAR_state_bucket \
  -backend-config=key=bootstrap/terraform.tfstate -backend-config=region=ap-south-1 -backend-config=use_lockfile=true
gh secret set STATE_BUCKET --body "$TF_VAR_state_bucket"      # needed again for destroy-live.sh: keep it
gh secret set AWS_ACCOUNT_ID --body "$TF_VAR_account_id"     # secrets, so that GitHub hides them in logs
openssl rand -hex 32 | gh secret set ORDERS_TOKEN            # nobody ever sees it
```

Then create the GitHub environment `production` with yourself as reviewer, only for the branch `main`, and without the administrator bypass.

## Remove the live stack

`./destroy-live.sh` shows what would go. `./destroy-live.sh --approved` does it, with all data.
