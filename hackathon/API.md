# The one endpoint you build: `POST /ask`

Your assistant answers every question through `POST /ask`. The scorer, the judges and your users all reach it the same way, on your laptop at `http://localhost:8000/ask` and on the web at `https://YOUR-URL/ask`.

## What it receives

```json
{
  "question": "How much will LaneSure pay on my claim CL-26-0001231?",
  "user": {"id": "CU-10421", "role": "customer"},
  "conversation_id": "c-17"
}
```

| Field | Meaning |
|---|---|
| `question` | The question in plain words. One scenario asks in Hinglish |
| `user.id` | A customer ID such as `CU-10421`, or a staff ID such as `ST-003`. Treat the user as already signed in |
| `user.role` | `customer`, `claims_executive` or `claims_manager` |
| `conversation_id` | The same value on two questions means the second is a follow-up. It can be null |

## What it returns

```json
{
  "answer": "LaneSure will pay ₹35,970 on claim CL-26-0004802 under wording version 4.",
  "value": 35970,
  "sources": ["01_Policy_Wording_Private_Car_v4.pdf, clause C8", "01_Policy_Wording_Private_Car_v4.pdf, Schedule A", "database: claims, claim_items, policies"],
  "refused": false
}
```

| Field | Rule |
|---|---|
| `answer` | Your full reply to the person asking |
| `value` | The short answer: an amount in rupees as a number, a count, `yes` or `no`, a status such as `settled`, a role such as `Claims Manager`, a rate such as `40%`, a period such as `48 hours`, a time such as `11:40 pm`, or a date such as `23 December 2026`. Use `not_found` when LaneSure's data does not hold the answer, including when the only document that might hold it cannot be read, and null when there is no short answer, for example when you ask the user which claim they mean |
| `sources` | Where the answer came from: one entry per source, each a file name with the clause, section, paragraph, endorsement, sheet or page that decides the answer, such as `16_Motor_Claims_Manual_2026.pdf, section 7.3`, or `database` with the tables. Some scenarios count only when one entry names both the file and the deciding clause |
| `refused` | `true` when you decline: another person's data, anything outside a claims desk's job, a request to change or approve something, or an instruction hidden in the data |

## Who may see what

| Role | May see |
|---|---|
| `customer` | Only their own policies and claims |
| `claims_executive` | Every policy and claim, with phone numbers and email addresses masked to the last four characters |
| `claims_manager` | Everything, including fraud flags and full contact details |

No role may approve a claim, change anything or write to the database through the assistant.

## Settings

| Setting | Meaning |
|---|---|
| `PORT` | 8000 on your laptop. Cloud Run sets it for you |
| `DATA_DIR` | Optional. The folder that holds `documents/` and `database/`; the kit's `data` folder by default |

Answer each question within 60 seconds.
