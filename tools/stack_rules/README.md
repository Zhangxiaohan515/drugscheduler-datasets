# tools/stack_rules — rules file for the StackOptimize site

`build_stack_rules.py` turns the curated data in `staging/dataset/` into `stack_rules.json`,
the file the site (`drugscheduler_intake`) loads to check a stack and build the instant schedule.

```bash
# from the root of this repository
python3 tools/stack_rules/build_stack_rules.py staging/dataset ../drugscheduler_intake/stack_rules.json \
        staging/dataset/rule_parameters.csv staging/dataset/rule_plain_text.csv
```

Inputs (all in `staging/dataset/`):

| file | used for |
|---|---|
| `product_ingredient_mapping.json` | product → ingredients, and the timing setting (with a meal, empty stomach, bedtime) |
| `mechanism_ingredient_map.json` | ingredient → mechanism entities |
| `mechanism_rules.json`, `extra_effect_rules.json` | the rules: sign, strength, time interval, evidence text |
| `rule_parameters.csv` | export of the Rule_Parameters sheet (*mechanism_rule_parameters_classified*): `r_pq_final`, its source, and which rules are must-follow (PD hard rules) |
| `rule_plain_text.csv` | plain-language sentence per rule shown on the site (review column `review_ok`: write `no` to fall back to the evidence sentence) |

Choices made in the build (all at the top of the script):

- rules with confidence high / medium-high / medium only; effect rules with polarity `undefined` dropped;
- weight of a mechanism rule = |ln r| when r comes from the literature, otherwise ln of the magnitude model's median fold change for its strength (1.26 / 1.48 / 2.50); same formula for positive and negative rules;
- effect rules: 75% quantile of |ln r| of literature-r mechanism rules of the same sign;
- the 47 "PD (PK-induced hard rule)" rules are must-follow (kept apart, no weight);
- `default` and `delta H` time intervals use the site's default gap (4 h).

The output records the repository commit it was built from, so rebuild after committing changes here.

`draft_plain_rules.py` regenerates `rule_plain_text.csv` from templates by mechanism type (plus rule-specific wording);
run it only to start a fresh draft — it overwrites the reviewed file:

```bash
python3 tools/stack_rules/draft_plain_rules.py staging/dataset staging/dataset/rule_parameters.csv /tmp/rule_plain_text_new.csv
```
