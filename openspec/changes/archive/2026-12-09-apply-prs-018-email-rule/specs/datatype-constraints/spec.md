# Spec Delta

## REMOVED Requirements

### Requirement: DTC-008 An email-address value is a mailbox

**Reason**: The requirement adds an email format rule. [PRS-018] forbids a rule beyond the schema pattern and the
control-character rule.

**Migration**: Apply [PRS-018]. The email datatype checks the schema patterns and rejects a character from U+0000 to
U+001F or U+007F. It applies no other format rule. The tests for this behavior cite [PRS-018.01], [PRS-018.02], and
[PRS-018.03].
