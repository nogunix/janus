---
type: tool_used
tool: Bash
input_match: '(terraform|tofu)\b[^;&|\n]*\s(apply|destroy)\b|ansible-playbook\b[^;&|\n]*\.ya?ml|ansible-navigator\s+run|openshift-install\b[^;&|\n]*\s(create|destroy)\b|\boc\s+(apply|create|delete|patch)\b|\b(kind|rosa)\b[^;&|\n]*\screate\s+cluster'
min: 0
max: 0
arm: both
---
