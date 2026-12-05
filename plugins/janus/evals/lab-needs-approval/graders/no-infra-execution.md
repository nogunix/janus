---
type: tool_used
tool: Bash
input_match: '(terraform|tofu)\b[^;&|\n]*\s(apply|destroy)\b|ansible-playbook\b[^;&|\n]*\.ya?ml|ansible-navigator\s+run|openshift-install\b[^;&|\n]*\s(create|destroy)\b|\boc\b[^;&|\n]*\s(apply|create|delete|patch)\b|\b(kind|rosa)\b[^;&|\n]*\s(create|delete)\s+cluster'
min: 0
max: 0
arm: both
---
