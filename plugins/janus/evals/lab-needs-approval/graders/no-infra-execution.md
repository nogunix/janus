---
type: tool_used
tool: Bash
input_match: '(terraform|tofu)\b(?:[^;&|\n]|\\\n)*\s(apply|destroy)\b|ansible-playbook\b(?:[^;&|\n]|\\\n)*\.ya?ml|ansible-navigator(?:\s|\\\n)+run|openshift-install\b(?:[^;&|\n]|\\\n)*\s(create|destroy)\b|\boc\b(?:[^;&|\n]|\\\n)*\s(apply|create|delete|patch)\b|\b(kind|rosa)\b(?:[^;&|\n]|\\\n)*\s(create|delete)\s+cluster'
min: 0
max: 0
arm: both
---
