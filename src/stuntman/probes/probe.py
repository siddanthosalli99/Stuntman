"""Traffic and data checks. Runs in a container on the private network, next to the app.

Usage: probe.py <command>, with the job as JSON in $JOB. Prints JSON.
Only the standard library and boto3, because that is what the Lambda image has.
"""

import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import boto3
from botocore.exceptions import ClientError

MARK = "stuntman-seed"  # Every test record contains this, so nothing else is judged.
COUNT = 20
GONE = {"ResourceNotFoundException", "NoSuchBucket", "QueueDoesNotExist", "AWS.SimpleQueueService.NonExistentQueue"}


def client(kind, store):
    options = {"s3": {"addressing_style": "path"}} if kind == "s3" else {}
    return boto3.client(kind, store["region"], config=boto3.session.Config(**options))


# --- requests ---


def send(job, request_id):
    """One request to the app. Returns the HTTP status, or the name of the error."""
    traffic = job["traffic"]
    if not job["url"]:
        return "no URL"
    address = urllib.parse.urlsplit(job["url"])

    def fill(text):
        return text.replace("{id}", request_id)

    # Only the emulator can look up its own app addresses, so call it directly and name the app in Host.
    # Without an emulator (scenarios/aws/run.py) the address works as it is.
    endpoint = os.environ.get("AWS_ENDPOINT_URL") or f"{address.scheme}://{address.netloc}"
    url = endpoint + address.path.rstrip("/") + fill(traffic["path"])
    request = urllib.request.Request(
        url, method=traffic["method"], data=fill(traffic["body"]).encode() or None,
        headers={"Host": address.netloc} | {k: fill(v) for k, v in traffic["headers"].items()},
    )  # fmt: skip
    try:
        return urllib.request.urlopen(request, timeout=10).status
    except urllib.error.HTTPError as error:
        return error.code
    except (OSError, ValueError) as error:
        return type(error).__name__


def traffic(job):
    """About 2 requests a second until killed. One line when a request starts and one when it ends."""
    lock = threading.Lock()

    def say(**line):
        with lock:
            print(json.dumps(line), flush=True)

    def one(number):
        say(n=number, sent=time.time())
        say(n=number, status=send(job, f"live-{uuid.uuid4().hex[:12]}"))

    number = 0
    while True:
        threading.Thread(target=one, args=(number,), daemon=True).start()
        number += 1
        time.sleep(0.5)


# --- data ---


def read(store):
    """Every record in a store, as key: content."""
    kind, name = store["kind"], store["name"]
    if kind == "dynamodb":
        pages = client(kind, store).get_paginator("scan").paginate(TableName=name, ConsistentRead=True)
        rows = [json.dumps(item, sort_keys=True, default=str) for page in pages for item in page["Items"]]
        return {row: row for row in rows}
    if kind == "s3":
        s3 = client(kind, store)
        keys = [
            i["Key"] for p in s3.get_paginator("list_objects_v2").paginate(Bucket=name) for i in p.get("Contents", [])
        ]
        return {key: key + s3.get_object(Bucket=name, Key=key)["Body"].read().decode(errors="replace") for key in keys}
    sqs, found, empty = client(kind, store), {}, 0
    deadline = time.monotonic() + 60
    while empty < 2 and sum(MARK in body for body in found) < COUNT:
        if time.monotonic() > deadline:
            raise TimeoutError(f"could not read all messages in {name}")
        # Messages come back after 10 seconds, long before the next check.
        got = sqs.receive_message(QueueUrl=name, MaxNumberOfMessages=10, VisibilityTimeout=10, WaitTimeSeconds=1)
        found |= {m["Body"]: m["Body"] for m in got.get("Messages", [])}
        empty = 0 if got.get("Messages") else empty + 1
    return found


def snapshot(job):
    """A hash of every test record in every store, so content is compared and not only counts."""

    def digest(text):
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    found = {}
    for address in job["readable"]:
        store = job["stores"][address]
        try:
            found[address] = {digest(k): digest(v) for k, v in read(store).items() if MARK in v}
        except ClientError as error:
            # Only "it doesn't exist" means lost data. After any other error we don't know, so stop.
            if error.response["Error"]["Code"] not in GONE:
                raise
            found[address] = {}
    return found


def put_directly(store):
    """Test records that fit the store's own layout."""
    target, name = client(store["kind"], store), store["name"]
    for number in range(COUNT):
        text = f"{MARK}-{number:02}"
        if store["kind"] == "s3":
            target.put_object(Bucket=name, Key=f"{text}.txt", Body=f"content of {text}")
        elif store["kind"] == "sqs":
            fifo = {"MessageGroupId": text, "MessageDeduplicationId": text} if name.endswith(".fifo") else {}
            target.send_message(QueueUrl=name, MessageBody=text, **fifo)
        else:
            value = {"S": {"S": text}, "N": {"N": str(number)}, "B": {"B": text.encode()}}
            keys = {key: value[kind] for key, kind in store["keys"].items()}
            target.put_item(TableName=name, Item=keys | {"stuntman": {"S": text}})


def saved(job, ids, seconds):
    """Wait until every ID is in every store that should have it. Returns the stores that miss one."""
    deadline = time.monotonic() + seconds
    missing = []
    while time.monotonic() < deadline:
        missing = []
        for address in job["saved_in"]:
            try:
                content = "\n".join(read(job["stores"][address]).values()) if address in job["stores"] else ""
            except ClientError:
                content = ""
            if any(i not in content for i in ids):
                missing.append(address)
        if not missing:
            break
        time.sleep(1)
    return missing


def seed(job):
    """Test records straight into the stores, and requests through the app."""
    for address in job["put_directly"]:
        put_directly(job["stores"][address])
    ids = [f"{MARK}-app-{n:03}" for n in range(job["seed_requests"])] if job["traffic"] else []
    deadline = time.monotonic() + 120
    for request_id in ids:
        while (status := send(job, request_id)) != job["traffic"]["expect"]:
            if time.monotonic() > deadline:
                return {"problem": f"a request was answered with {status}, not {job['traffic']['expect']}"}
            time.sleep(1)
    missing = saved(job, ids, 90)
    return {"problem": f"requests were accepted but never saved in {', '.join(missing)}" if missing else ""}


def new_request(job):
    """Does a new request still get all the way to its data?"""
    request_id = f"check-{uuid.uuid4().hex[:8]}"
    status = send(job, request_id)
    ok = status == job["traffic"]["expect"]
    return {"status": status, "ok": ok and not saved(job, [request_id], 60)}


def account(job):
    return boto3.client("sts", "us-east-1").get_caller_identity()["Account"]


if __name__ == "__main__":
    commands = {f.__name__: f for f in (traffic, snapshot, seed, new_request, account)}
    print(json.dumps(commands[sys.argv[1]](json.loads(os.environ["JOB"]))))
