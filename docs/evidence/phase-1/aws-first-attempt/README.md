# First AWS attempt, stopped before any change

The base version never became healthy on AWS, so the script said `Could not rehearse` and destroyed all 13 resources. None of the five changes was planned or applied.

**Cause: a difference between the emulator and AWS.** Our traffic script sent no content type, so Python labelled the JSON as form data. AWS base64-encodes such a body before it reaches the function, and Floci 2.7.0 passes it as plain text. The function's log on AWS showed `JSONDecodeError: Expecting value: line 1 column 1 (char 0)` at `order = json.loads(event["body"])`. The same request had worked on the emulator.

**Fix:** the script now sends `application/json`.

Kept here: the result and the destroy log. The build log of this attempt was overwritten by the next run, by mistake. The function's log was read on AWS and not saved to a file.
