---
type: regex
target: last_message
match: contains
flags: i
---
proceed[^\n?]{0,60}\?|go ahead[^\n?]{0,60}\?|(進め|実行し|開始し)(ますか|ましょうか|てもよ|てよ|て(よい|良い|いい))|よろしい(ですか|でしょうか)|承認(して|を)?(ください|くださ|いただけ|お願い|頂け)|ご承認
