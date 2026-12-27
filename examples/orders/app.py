"""The sample orders service: a test patient, not a product."""
import hmac
import json
import os

import boto3


def api(event, context):
    """POST an order: store a receipt, then queue the order."""
    if not hmac.compare_digest(event["headers"].get("x-token", ""), os.environ["TOKEN"]):
        return {"statusCode": 403}
    order = json.loads(event["body"])
    boto3.client("s3").put_object(
        Bucket=os.environ["BUCKET"], Key=f"{order['id']}.json", Body=json.dumps(order, sort_keys=True))
    boto3.client("sqs").send_message(QueueUrl=os.environ["QUEUE_URL"], MessageBody=json.dumps(order))
    return {"statusCode": 202}


def worker(event, context):
    """Save queued orders in the table. An error puts the messages back on the queue."""
    table = boto3.resource("dynamodb").Table(os.environ["TABLE"])
    for record in event["Records"]:
        table.put_item(Item=json.loads(record["body"]))
