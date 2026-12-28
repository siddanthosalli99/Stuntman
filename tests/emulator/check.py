"""Step A: does the pinned emulator behave as docs/emulator-check.md says?

Runs inside the private network (see run.sh). Usage: check.py <check name>
Exits non-zero when an observation differs from what is expected.
"""

import io
import json
import socket
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

REGION = "ap-south-1"
RUN = uuid.uuid4().hex[:8]
failed = False


def client(service, creds=None):
    keys = (
        {}
        if creds is None
        else {
            "aws_access_key_id": creds["AccessKeyId"],
            "aws_secret_access_key": creds["SecretAccessKey"],
            "aws_session_token": creds["SessionToken"],
        }
    )
    return boto3.client(service, region_name=REGION, config=Config(retries={"total_max_attempts": 1}), **keys)


def expect(name, actual, expected):
    global failed
    ok = actual == expected
    failed = failed or not ok
    print(f"{'ok   ' if ok else 'DIFF '} {name}: {actual}" + ("" if ok else f" (expected {expected})"), flush=True)


def outcome(call, **kwargs):
    """'allowed', or the error code."""
    try:
        call(**kwargs)
        return "allowed"
    except ClientError as error:
        return error.response["Error"]["Code"]


def denied(result):
    return "denied" if "AccessDenied" in result or "Forbidden" in result else result


def role(name, statements, service="lambda.amazonaws.com"):
    iam = client("iam")
    arn = iam.create_role(
        RoleName=f"{name}-{RUN}",
        AssumeRolePolicyDocument=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": "sts:AssumeRole",
                        "Principal": {"Service": service, "AWS": "arn:aws:iam::000000000000:root"},
                    }
                ],
            }
        ),
    )["Role"]["Arn"]
    if statements:
        iam.put_role_policy(
            RoleName=f"{name}-{RUN}",
            PolicyName="p",
            PolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": statements}),
        )
    return arn


def assume(arn):
    return client("sts").assume_role(RoleArn=arn, RoleSessionName="check")["Credentials"]


def queue(name):
    sqs = client("sqs")
    url = sqs.create_queue(QueueName=f"{name}-{RUN}")["QueueUrl"]
    return url, sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]


def sqs_direct():
    (url, arn), (other, _) = queue("exact"), queue("other")
    sender = client("sqs", assume(role("sender", [{"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": arn}])))
    nobody = client("sqs", assume(role("nobody", [])))
    root = client("sqs")
    expect(
        "role may send to the exact queue ARN",
        denied(outcome(sender.send_message, QueueUrl=url, MessageBody="x")),
        "allowed",
    )
    expect("same role, another queue", denied(outcome(sender.send_message, QueueUrl=other, MessageBody="x")), "denied")
    expect("same role, another action", denied(outcome(sender.receive_message, QueueUrl=url)), "denied")
    expect("role without a policy", denied(outcome(nobody.send_message, QueueUrl=url, MessageBody="x")), "denied")
    expect(
        "the test key skips the checks", denied(outcome(root.send_message, QueueUrl=other, MessageBody="x")), "allowed"
    )


HANDLER = """
import os, boto3
from botocore.exceptions import ClientError
def handler(event, context):
    sqs = boto3.client("sqs")
    def send(url):
        try:
            sqs.send_message(QueueUrl=url, MessageBody="x"); return "allowed"
        except ClientError as e: return e.response["Error"]["Code"]
    return {"exact": send(event["exact"]), "other": send(event["other"]),
            "who": boto3.client("sts").get_caller_identity()["Arn"].split("/")[1],
            "endpoint": os.environ.get("AWS_ENDPOINT_URL", "not set")}
"""


def make_function(name, role_arn, code=HANDLER):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("h.py", code)
    lam = client("lambda")
    lam.create_function(
        FunctionName=f"{name}-{RUN}",
        Runtime="python3.14",
        Role=role_arn,
        Handler="h.handler",
        Code={"ZipFile": data.getvalue()},
        Timeout=20,
        MemorySize=256,
    )
    lam.get_waiter("function_active_v2").wait(FunctionName=f"{name}-{RUN}")
    return f"{name}-{RUN}"


def invoke(function, event):
    return json.load(client("lambda").invoke(FunctionName=function, Payload=json.dumps(event))["Payload"])


def lambda_role():
    (url, arn), (other, _) = queue("exact"), queue("other")
    # sts:GetCallerIdentity needs no permission on AWS.
    function = make_function("sender", role("fn", [{"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": arn}]))
    result = invoke(function, {"exact": url, "other": other})
    print("      raw:", json.dumps(result))
    expect("the Lambda runs as its own role", result.get("who"), f"fn-{RUN}")
    expect("the Lambda may send to the exact queue ARN", denied(result.get("exact", "")), "allowed")
    expect("the Lambda may not send to another queue", denied(result.get("other", "")), "denied")
    client("iam").delete_role_policy(RoleName=f"fn-{RUN}", PolicyName="p")
    started, answer = time.monotonic(), "allowed"
    while answer == "allowed" and time.monotonic() - started < 20:
        answer = denied(invoke(function, {"exact": url, "other": other}).get("exact", ""))
    expect("a running Lambda loses access when the policy goes", answer, "denied")
    print(f"      noticed after {time.monotonic() - started:.1f}s in the emulator")


def queue_policy():
    url, arn = queue("policy")
    allowed = client("sqs", assume(role("qp", [{"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": arn}])))
    expect("before the queue policy", denied(outcome(allowed.send_message, QueueUrl=url, MessageBody="x")), "allowed")
    client("sqs").set_queue_attributes(
        QueueUrl=url,
        Attributes={
            "Policy": json.dumps(
                {
                    "Version": "2012-10-17",
                    "Statement": [{"Effect": "Deny", "Principal": "*", "Action": "sqs:SendMessage", "Resource": arn}],
                }
            )
        },
    )
    expect(
        "a Deny in the queue policy is enforced",
        denied(outcome(allowed.send_message, QueueUrl=url, MessageBody="x")),
        "denied",
    )


def api_policy():
    """A REST API with a mock integration, called without and with a Deny policy."""
    api = client("apigateway")
    api_id = api.create_rest_api(name=f"api-{RUN}")["id"]
    root = api.get_resources(restApiId=api_id)["items"][0]["id"]
    api.put_method(restApiId=api_id, resourceId=root, httpMethod="GET", authorizationType="NONE")
    api.put_method_response(restApiId=api_id, resourceId=root, httpMethod="GET", statusCode="200")
    api.put_integration(
        restApiId=api_id,
        resourceId=root,
        httpMethod="GET",
        type="MOCK",
        requestTemplates={"application/json": '{"statusCode": 200}'},
    )
    api.put_integration_response(
        restApiId=api_id,
        resourceId=root,
        httpMethod="GET",
        statusCode="200",
        responseTemplates={"application/json": "{}"},
    )
    api.create_deployment(restApiId=api_id, stageName="s")
    url = f"http://floci:4566/restapis/{api_id}/s/_user_request_/"
    expect("API without a policy answers", http_status(url), 200)
    for effect, status in (("Allow", 200), ("Deny", 403)):
        policy = {
            "Version": "2012-10-17",
            "Statement": [{"Effect": effect, "Principal": "*", "Action": "execute-api:Invoke", "Resource": "*"}],
        }
        api.update_rest_api(
            restApiId=api_id, patchOperations=[{"op": "replace", "path": "/policy", "value": json.dumps(policy)}]
        )
        api.create_deployment(restApiId=api_id, stageName="s")
        expect(f"API with a policy that says {effect}", http_status(url), status)


def http_status(url):
    try:
        return urllib.request.urlopen(url, timeout=5).status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError as error:
        return type(error).__name__


def network():
    ec2 = client("ec2")
    vpc = ec2.create_vpc(CidrBlock="10.9.0.0/16")["Vpc"]["VpcId"]
    subnet = ec2.create_subnet(VpcId=vpc, CidrBlock="10.9.1.0/24")["Subnet"]["SubnetId"]
    return ec2, vpc, subnet


def security_groups():
    ec2, vpc, subnet = network()
    group = ec2.create_security_group(GroupName=f"sg-{RUN}", Description="x", VpcId=vpc)["GroupId"]
    eni = ec2.create_network_interface(SubnetId=subnet, Groups=[group])["NetworkInterface"]["NetworkInterfaceId"]
    expect("deleting a security group in use", outcome(ec2.delete_security_group, GroupId=group), "DependencyViolation")
    ec2.delete_network_interface(NetworkInterfaceId=eni)
    expect("deleting it once unused", outcome(ec2.delete_security_group, GroupId=group), "allowed")


def s3_names():
    s3 = client("s3")
    place = {"CreateBucketConfiguration": {"LocationConstraint": REGION}}
    expect("first bucket", outcome(s3.create_bucket, Bucket=f"stuntman-{RUN}", **place), "allowed")
    expect(
        "same name, same account",
        outcome(s3.create_bucket, Bucket=f"stuntman-{RUN}", **place),
        "BucketAlreadyOwnedByYou",
    )
    # On AWS this public dataset bucket belongs to somebody else: BucketAlreadyExists.
    expect(
        "KNOWN GAP: a name that is taken on real AWS",
        outcome(s3.create_bucket, Bucket="noaa-ghcn-pds", **place),
        "allowed",
    )
    s3.delete_bucket(Bucket="noaa-ghcn-pds")


def timing():
    ddb = client("dynamodb")
    started = time.monotonic()
    ddb.create_table(
        TableName=f"t-{RUN}",
        BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
    )
    status = ddb.describe_table(TableName=f"t-{RUN}")["Table"]["TableStatus"]
    print(f"      status {time.monotonic() - started:.2f}s after create: {status}")
    expect("KNOWN GAP: a table is ready at once (AWS takes seconds)", status, "ACTIVE")


def rds():
    db = client("rds")
    db.create_db_instance(
        DBInstanceIdentifier=f"db-{RUN}",
        Engine="postgres",
        DBInstanceClass="db.t4g.micro",
        AllocatedStorage=20,
        MasterUsername="stunt",
        MasterUserPassword=uuid.uuid4().hex,
    )
    status, endpoint = "", {}
    while status != "available" and time.monotonic() < DEADLINE:
        found = db.describe_db_instances(DBInstanceIdentifier=f"db-{RUN}")["DBInstances"][0]
        status, endpoint = found["DBInstanceStatus"], found.get("Endpoint", {})
        time.sleep(1)
    expect("RDS instance", status, "available")
    # A real PostgreSQL server answers an SSLRequest with one byte, S or N.
    with socket.create_connection((endpoint["Address"], endpoint["Port"]), timeout=5) as conn:
        conn.sendall(struct.pack("!ii", 8, 80877103))
        expect("a real PostgreSQL server answers", conn.recv(1) in (b"S", b"N"), True)


def ec2_instance():
    ec2, _, subnet = network()
    instance = ec2.run_instances(
        ImageId="ami-alpine", InstanceType="t3.micro", SubnetId=subnet, MinCount=1, MaxCount=1
    )["Instances"][0]["InstanceId"]
    state = ""
    while state != "running" and time.monotonic() < DEADLINE:
        state = ec2.describe_instances(InstanceIds=[instance])["Reservations"][0]["Instances"][0]["State"]["Name"]
        time.sleep(1)
    expect("EC2 instance", state, "running")


def ecs_task():
    """A web server in a task whose security group lets nothing in."""
    ec2, vpc, subnet = network()
    group = ec2.create_security_group(GroupName=f"closed-{RUN}", Description="x", VpcId=vpc)["GroupId"]
    ecs = client("ecs")
    ecs.create_cluster(clusterName=f"c-{RUN}")
    ecs.register_task_definition(
        family=f"web-{RUN}",
        networkMode="awsvpc",
        requiresCompatibilities=["FARGATE"],
        cpu="256",
        memory="512",
        containerDefinitions=[
            {
                "name": "web",
                "image": sys.argv[2],
                "essential": True,
                "entryPoint": ["python"],
                "command": ["-m", "http.server", "8080", "--directory", "/opt"],
                "portMappings": [{"containerPort": 8080}],
            }
        ],
    )
    task = ecs.run_task(
        cluster=f"c-{RUN}",
        taskDefinition=f"web-{RUN}",
        launchType="FARGATE",
        networkConfiguration={"awsvpcConfiguration": {"subnets": [subnet], "securityGroups": [group]}},
    )["tasks"][0]["taskArn"]
    status, found = "", {}
    while status not in ("RUNNING", "STOPPED") and time.monotonic() < DEADLINE:
        found = ecs.describe_tasks(cluster=f"c-{RUN}", tasks=[task])["tasks"][0]
        status = found["lastStatus"]
        time.sleep(1)
    expect("ECS task", status, "RUNNING")
    print(
        "      raw:", json.dumps({k: found.get(k) for k in ("containers", "attachments", "stoppedReason")}, default=str)
    )


DEADLINE = time.monotonic() + 60
CHECKS = {
    f.__name__: f
    for f in (
        sqs_direct,
        lambda_role,
        queue_policy,
        api_policy,
        security_groups,
        s3_names,
        timing,
        rds,
        ec2_instance,
        ecs_task,
    )
}

if __name__ == "__main__":
    CHECKS[sys.argv[1]]()
    sys.exit(failed)
