# How an own-damage claim works, in ten minutes

You need nothing beyond this page and the documents in `data/` to handle every scenario.

## 1. The journey of one claim

A customer's car is damaged in an accident or a flood. The customer reports it, which LaneSure calls intimation. A surveyor inspects the damage, in person for a large estimate and on photographs for a small one, and lists every part that needs replacing with its cost and labour. The claims desk then works out what LaneSure owes under the policy, and a person with the right authority approves it. The money goes to the garage (cashless) or to the customer (reimbursement).

| Status in the database | What it means |
|---|---|
| intimated | Reported, survey not done yet |
| surveyed | Survey done, assessment pending |
| assessed | Parts and labour agreed, payable amount not yet approved |
| approved | Payable amount approved, payment pending |
| settled | Paid |
| rejected | Declined with a reason |
| referred | Waiting for a Claims Manager, usually because it was reported late |

## 2. Seven rules decide most answers

1. **The policy start date picks the wording.** A policy that started before 1 October 2026 follows wording version 3 for its whole year, even for an accident in November. A policy that started on or after 1 October 2026 follows version 4, and version 5 applies to policies starting on or after 15 December 2026.
2. **Depreciation comes off replaced parts, never off labour.** The rate depends on the part's material and, for metal, on the car's age in completed months.
3. **Two deductibles come off every claim.** The compulsory deductible depends on engine size and wording version. The voluntary deductible is whatever the customer chose, and it is in the policy record.
4. **Add-ons change the sum.** Nil Depreciation removes depreciation, except on tyres, tubes and batteries, for the first two claims in a policy year. Consumables pays for engine oil, nuts and the like. Engine Protect pays for water damage to the engine, which is otherwise excluded.
5. **A big enough loss becomes a total loss.** When repairs would cost more than 75 percent of the car's insured value, LaneSure pays the insured value less the deductibles.
6. **The wording beats everything else.** The FAQ page and the brochure simplify, and they are wrong in places.
7. **Circulars and bulletins change things for a period.** A circular can relax a rule for certain cities and dates, and a bulletin can suspend a garage from cashless repair.

## 3. One claim, worked through

A Swift (1,197 cc) on a policy that started on 10 August 2026, so wording version 3 applies. It was first registered on 15 March 2023, and the accident was on 2 November 2026, so the car is 43 completed months old. The customer chose a voluntary deductible of ₹2,500 and has no add-ons.

| Part | Material | Part cost | Depreciation | After depreciation | Labour |
|---|---|---|---|---|---|
| Front door | Metal, 43 months old | ₹18,000 | 25% | ₹13,500 | ₹4,000 |
| Front bumper | Plastic | ₹6,000 | 50% in version 3 | ₹3,000 | ₹1,000 |
| Windshield | Glass | ₹5,000 | Nil | ₹5,000 | ₹500 |

Parts after depreciation come to ₹21,500 and labour to ₹5,500, which makes ₹27,000. Less the compulsory deductible of ₹1,000 and the voluntary deductible of ₹2,500, LaneSure pays **₹23,500**. Had the same policy started on 20 October 2026, version 4 would apply. The bumper would then lose 40 percent instead of 50, the compulsory deductible would be ₹1,500, and LaneSure would pay ₹23,600.

## 4. Twelve terms

| Term | Meaning |
|---|---|
| IDV | Insured Declared Value, the most LaneSure pays for own damage |
| Own damage | Damage to the customer's own car |
| Intimation | Reporting the claim to LaneSure |
| Survey | The inspection that lists parts, costs and labour |
| Depreciation | The share of a replaced part's cost the customer bears, for wear |
| Compulsory deductible | The fixed amount the customer bears on every claim |
| Voluntary deductible | The extra amount the customer chose to bear for a cheaper premium |
| Nil Depreciation | The add-on that removes depreciation for two claims a year |
| Consumables | Oil, coolant, nuts, bolts and clips used up in a repair |
| Constructive total loss | Repairs above 75 percent of the IDV, settled as a total loss |
| NCB | No Claim Bonus, a premium discount that is lost after a paid claim |
| Network garage | A garage where cashless repair is allowed on the repair date |
