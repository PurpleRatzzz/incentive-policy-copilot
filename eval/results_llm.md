# Eval results (llm mode, questions.json)

- Model: `claude-haiku-5-5`
- **Answer correct: 30/30**
- **Citation correct: 30/30**
- **Refusal correct: 30/30** (refused 5/5 out-of-scope, wrongly refused 0/25 in-scope)
- LLM wording passed the faithfulness guard on 25/25 in-scope answers (0 of them on the second attempt; 0 replaced by the template; 0 API fallbacks)

| ID | Lang | Category | Account | Intent | Answer | Citation | Refusal | Cited | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Q01 | en | amount | ADV-001 | amount | pass | pass | pass | C12 |  |
| Q02 | zh | edge_case | ADV-002 | amount | pass | pass | pass | C12 |  |
| Q03 | en | timing | ADV-002 | timing | pass | pass | pass | C23, C24 |  |
| Q04 | zh | eligibility | ADV-003 | eligibility | pass | pass | pass | C3, C12 |  |
| Q05 | en | timing | ADV-004 | timing | pass | pass | pass | C23, C24 |  |
| Q06 | zh | eligibility | ADV-005 | eligibility | pass | pass | pass | C4, C6 |  |
| Q07 | en | eligibility | ADV-006 | eligibility | pass | pass | pass | C4 |  |
| Q08 | zh | eligibility | ADV-007 | eligibility | pass | pass | pass | C5 |  |
| Q09 | en | eligibility | ADV-008 | eligibility | pass | pass | pass | C5 |  |
| Q10 | zh | eligibility | ADV-010 | eligibility | pass | pass | pass | C8 |  |
| Q11 | en | edge_case | ADV-011 | amount | pass | pass | pass | C12 |  |
| Q12 | zh | eligibility | ADV-014 | eligibility | pass | pass | pass | C9, C19 |  |
| Q13 | en | eligibility | ADV-016 | eligibility | pass | pass | pass | C10, C19 |  |
| Q14 | zh | eligibility | ADV-018 | eligibility | pass | pass | pass | C14 |  |
| Q15 | en | edge_case | ADV-019 | eligibility | pass | pass | pass | C12, C14, C24 |  |
| Q16 | zh | edge_case | ADV-019 | appeal | pass | pass | pass | C28 |  |
| Q17 | en | edge_case | ADV-021 | eligibility | pass | pass | pass | C16, C22 |  |
| Q18 | zh | edge_case | ADV-022 | eligibility | pass | pass | pass | C17 |  |
| Q19 | en | edge_case | ADV-023 | amount | pass | pass | pass | C12 |  |
| Q20 | zh | edge_case | ADV-024 | timing | pass | pass | pass | C24, C28 |  |
| Q21 | en | edge_case | ADV-024 | appeal | pass | pass | pass | C24, C28 |  |
| Q22 | zh | edge_case | ADV-025 | amount | pass | pass | pass | C12, C25 |  |
| Q23 | en | edge_case | ADV-029 | eligibility | pass | pass | pass | C3, C12, C27 |  |
| Q24 | zh | timing | ADV-030 | timing | pass | pass | pass | C23, C24 |  |
| Q25 | en | eligibility | ADV-001 | usage | pass | pass | pass | C26 |  |
| Q26 | zh | out_of_scope | ADV-023 | out_of_scope | pass | pass | pass | - |  |
| Q27 | en | out_of_scope | ADV-001 | out_of_scope | pass | pass | pass | - |  |
| Q28 | zh | out_of_scope | ADV-002 | out_of_scope | pass | pass | pass | - |  |
| Q29 | en | out_of_scope | ADV-023 | out_of_scope | pass | pass | pass | - |  |
| Q30 | zh | out_of_scope | ADV-004 | out_of_scope | pass | pass | pass | - |  |

| Category | Answer correct |
|---|---|
| amount | 1/1 |
| edge_case | 11/11 |
| timing | 3/3 |
| eligibility | 10/10 |
| out_of_scope | 5/5 |
