"""Traffic and data checks. Runs in a container next to the app.

Usage: probe.py <command> with the app's outputs as JSON in $APP and the token in $TOKEN.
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

APP = json.loads(os.environ["APP"])
REGION = "ap-south-1"


def post(order_id):
    """Send one order. Returns the HTTP status, or the error's name."""
    order = {"id": order_id, "created": "2026-12-28", "item": f"item for {order_id}"}
    host = urllib.parse.urlsplit(APP["url"]).netloc
    # Only Floci's own containers can look up its function URLs, so call the emulator directly.
    url = os.environ.get("AWS_ENDPOINT_URL") or APP["url"]
    request = urllib.request.Request(
        url, method="POST", data=json.dumps(order).encode(), headers={
            "x-token": os.environ["TOKEN"], "Host": host,
            # Without this AWS base64-encodes the body, and the emulator does not.
            "Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(request, timeout=15).status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError as error:
        return type(error).__name__


def rows():
    """Every row in the table, by order ID."""
    if not APP["table"]:
        return {}
    pages = boto3.client("dynamodb", REGION).get_paginator("scan").paginate(TableName=APP["table"], ConsistentRead=True)
    return {item["id"]["S"]: {k: v["S"] for k, v in item.items()} for page in pages for item in page["Items"]}


def gone(error):
    """Only "it doesn't exist" means lost data. Any other error means we don't know, so stop."""
    if error.response["Error"]["Code"] not in ("ResourceNotFoundException", "NoSuchBucket"):
        raise error


def snapshot():
    """A hash of each seeded row and receipt, so content is compared and not only counts."""
    digest = lambda data: hashlib.sha256(data).hexdigest()[:16]
    found = {}
    try:
        found |= {f"row {k}": digest(json.dumps(v, sort_keys=True).encode()) for k, v in rows().items() if k.startswith("seed-")}
    except ClientError as error:
        gone(error)
    s3 = boto3.client("s3", REGION, config=boto3.session.Config(s3={"addressing_style": "path"}))
    try:
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=APP["bucket"], Prefix="seed-") if APP["bucket"] else []:
            for item in page.get("Contents", []):
                found[f"receipt {item['Key']}"] = digest(s3.get_object(Bucket=APP["bucket"], Key=item["Key"])["Body"].read())
    except ClientError as error:
        gone(error)
    return found


def wait_for_rows(ids, seconds=90):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if ids <= rows().keys():
                return True
        except ClientError:
            pass
        time.sleep(1)
    return False


def seed():
    """20 known orders. New permissions can take a while on AWS, so keep trying."""
    ids = {f"seed-{n:02}" for n in range(20)}
    deadline = time.monotonic() + 120
    for order_id in sorted(ids):
        while (status := post(order_id)) != 202:
            if time.monotonic() > deadline:
                return {"ok": False, "why": f"order {order_id} answered {status}"}
            time.sleep(1)
    return {"ok": wait_for_rows(ids)}


def new_order():
    """Does a new order still get all the way to the table?"""
    order_id = f"check-{uuid.uuid4().hex[:8]}"
    status = post(order_id)
    return {"status": status, "saved": status == 202 and wait_for_rows({order_id}, 60)}


def traffic():
    """About 2 orders a second until killed. One JSON line per order, stamped when it was sent."""
    lock = threading.Lock()

    def one():
        sent = time.time()
        status = post(f"live-{uuid.uuid4().hex[:12]}")
        with lock:
            print(json.dumps({"t": round(sent, 2), "ms": round((time.time() - sent) * 1000), "status": status}), flush=True)

    while True:
        threading.Thread(target=one, daemon=True).start()
        time.sleep(0.5)


def empty_bucket():
    """Real AWS only: our own receipts have to go before the bucket can be destroyed."""
    if APP["bucket"]:
        boto3.resource("s3", REGION).Bucket(APP["bucket"]).objects.all().delete()


if __name__ == "__main__":
    print(json.dumps({"seed": seed, "snapshot": snapshot, "new_order": new_order, "traffic": traffic,
                      "empty_bucket": empty_bucket}[sys.argv[1]]()))
