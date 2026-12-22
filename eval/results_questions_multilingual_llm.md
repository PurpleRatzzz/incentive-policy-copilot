# Eval results (llm mode, questions_multilingual.json)

- Model: `claude-haiku-5-5`
- **Answer correct: 28/28**
- **Citation correct: 28/28**
- **Refusal correct: 28/28** (refused 3/3 out-of-scope, wrongly refused 0/25 in-scope)
- **Reply in the language of the question: 28/28**
- LLM wording passed the faithfulness guard on 25/25 in-scope answers (0 of them on the second attempt; 0 replaced by the template; 0 API fallbacks)

| ID | Lang | Category | Account | Intent | Answer | Citation | Refusal | Cited | Notes |
|---|---|---|---|---|---|---|---|---|---|
| M01 | ja | amount | ADV-002 | amount | pass | pass | pass | C12 |  |
| M02 | es | timing | ADV-002 | timing | pass | pass | pass | C23, C24 |  |
| M03 | fr | eligibility | ADV-006 | eligibility | pass | pass | pass | C4 |  |
| M04 | de | amount | ADV-002 | amount | pass | pass | pass | C12 |  |
| M05 | ru | timing | ADV-024 | timing | pass | pass | pass | C24, C28 |  |
| M06 | it | appeal | ADV-019 | appeal | pass | pass | pass | C28 |  |
| M07 | ko | usage | ADV-001 | usage | pass | pass | pass | C26 |  |
| M08 | tr | eligibility | ADV-018 | eligibility | pass | pass | pass | C14 |  |
| M09 | th | out_of_scope | ADV-001 | out_of_scope | pass | pass | pass | - |  |
| M10 | vi | amount | ADV-023 | amount | pass | pass | pass | C12 |  |
| M11 | id | eligibility | ADV-010 | eligibility | pass | pass | pass | C8 |  |
| M12 | ms | timing | ADV-002 | timing | pass | pass | pass | C23, C24 |  |
| M13 | ar | timing | ADV-024 | timing | pass | pass | pass | C24, C28 |  |
| M14 | pt | amount | ADV-002 | amount | pass | pass | pass | C12 |  |
| M15 | sv | amount | ADV-023 | amount | pass | pass | pass | C12 |  |
| M16 | pl | amount | ADV-002 | amount | pass | pass | pass | C12 |  |
| M17 | cs | eligibility | ADV-006 | eligibility | pass | pass | pass | C4 |  |
| M18 | el | timing | ADV-002 | timing | pass | pass | pass | C23, C24 |  |
| M19 | et | out_of_scope | ADV-001 | out_of_scope | pass | pass | pass | - |  |
| M20 | bg | eligibility | ADV-018 | eligibility | pass | pass | pass | C14 |  |
| M21 | lv | eligibility | ADV-006 | eligibility | pass | pass | pass | C4 |  |
| M22 | lt | usage | ADV-001 | usage | pass | pass | pass | C26 |  |
| M23 | sl | appeal | ADV-019 | appeal | pass | pass | pass | C28 |  |
| M24 | hr | eligibility | ADV-010 | eligibility | pass | pass | pass | C8 |  |
| M25 | sk | out_of_scope | ADV-001 | out_of_scope | pass | pass | pass | - |  |
| M26 | nl | timing | ADV-024 | timing | pass | pass | pass | C24, C28 |  |
| M27 | en-GB | appeal | ADV-019 | appeal | pass | pass | pass | C28 |  |
| M28 | es-419 | eligibility | ADV-018 | eligibility | pass | pass | pass | C14 |  |

| Category | Answer correct |
|---|---|
| amount | 6/6 |
| timing | 6/6 |
| eligibility | 8/8 |
| appeal | 3/3 |
| usage | 2/2 |
| out_of_scope | 3/3 |
