#!/usr/bin/env bash
# Lists everything of ours that is still on AWS. Read-only. Prints "nothing left" when clean.
set -euo pipefail
export AWS_REGION=ap-south-1 AWS_PAGER=
q() { aws "$@" --output text | tr '\t' '\n' | { grep -E 'stuntman-orders|noaa-ghcn-pds' || true; } | sed "s/^/$1: /"; }
left=$(
  q lambda list-functions --query 'Functions[].FunctionName'
  q lambda list-event-source-mappings --query 'EventSourceMappings[].EventSourceArn' | sed -E 's/[0-9]{12}/<account>/'
  q sqs list-queues --query 'QueueUrls' | sed -E 's/[0-9]{12}/<account>/'
  q dynamodb list-tables --query 'TableNames'
  q s3api list-buckets --query 'Buckets[].Name'
  q logs describe-log-groups --query 'logGroups[].logGroupName'
  q iam list-roles --query 'Roles[].RoleName'
  for kind in Vpcs Subnets SecurityGroups; do
    q ec2 "describe-$(sed -E 's/([a-z])([A-Z])/\1-\L\2/; s/.*/\L&/' <<<$kind)" --query "$kind[].Tags[?Key=='Name'].Value[]"
  done
  q ec2 describe-network-interfaces --query "NetworkInterfaces[].TagSet[?Key=='Name'].Value[]"
)
if [ -n "$left" ]; then echo "$left"; exit 1; fi
echo "nothing left"
