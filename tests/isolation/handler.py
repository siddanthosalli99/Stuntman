import subprocess


def handler(event, context):
    result = subprocess.run(
        ["bash", "/var/task/probe.sh", event["aws_ip"], event["host"]],
        capture_output=True,
        text=True,
        timeout=50,
    )
    return result.stdout + result.stderr
