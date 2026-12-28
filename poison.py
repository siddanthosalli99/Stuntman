import json
evil = "@siddanthosalli99 <script>alert(1)</script> [click](https://evil.example) ![x](https://evil.example/x.png) </td></table> | `x` | #1"
json.dump({"verdict": "Passed", "reasons": [evil], "base": evil, "head": evil, "emulator": evil, "seeded": {evil: 1},
  "changes": [{"address": evil, "type": evil, "action": evil, "coverage": "Tested", "why": evil}], "not_checked": [evil],
  "after_change": {"apply_errors": [evil]}, "pull_request": 1}, open("report.json", "w"))
