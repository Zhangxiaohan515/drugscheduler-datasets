"""Build stack_rules.json for the StackOptimize browser (instant Stack check and in-browser schedule).

Usage:  python3 build_stack_rules.py <dataset_dir> <out.json> [rule_parameters_sheet] [plain_csv]
        plain_csv = reviewed rule_plain_drafts.csv (draft_plain_rules.py); its `plain` text is shown
        instead of the evidence sentence, unless review_ok is 'no'
        dataset_dir = folder with product_ingredient_mapping.json, mechanism_rules.json,
                      mechanism_ingredient_map.json, extra_effect_rules.json (e.g. staging/dataset)

What goes in (and what stays out):
  - products: PROD id -> ingredient ids, plus a context tag from setting_type
  - mechanism map: ingredient id -> mechanism ids (forms that share a rule)
  - rules: mechanism rules (between mechanism ids) and extra-effect rules (between ingredient ids)
    with sign, strength, minimum gap and a one-sentence reason
  - left out on purpose: source URLs, SUPP.AI links, full evidence text, r values
Choices (all editable below):
  - only rules with confidence high / medium-high / medium (the set used in P1)
  - mechanism weight b = |ln r_pq_final| for rules whose r comes from the literature (Rule_Parameters sheet),
    the same for positive and negative rules (symmetric; the gain/loss ratio λ is left to the choice data).
    Every other rule: ln of the magnitude model's median fold change for its strength
    (1.26 minor, 1.48 moderate, 2.50 major)
  - rules the sheet marks "PD (PK-induced hard rule)" are must-follow constraints (hard), with no weight
  - effect weight = 75% quantile of |ln r| of the same-sign mechanism rules with a literature r
  - 'default' and 'delta H' time intervals both use the page default gap ΔT (4 h)
  - effect rules with polarity 'undefined' are dropped
"""
import json, sys, re, subprocess, datetime, statistics, csv, io, math

KEEP_CONF = {'high', 'medium-high', 'medium'}
# Rules without a literature r: the magnitude model's predictive median fold change by strength
# (1.26 minor, 1.48 moderate, 2.50 major), m = ln(fold change).
STRENGTH_FC = {'minor': 1.26, 'moderate': 1.48, 'major': 2.50}
STRENGTH_W = {k: round(math.log(v), 4) for k, v in STRENGTH_FC.items()}
CONTEXT_W = 0.289
SETTING_TO_CONTEXT = {            # product setting_type -> (context tag, required?)
    'meal_preferred': ('with_meal', False), 'meal_required': ('with_meal', True),
    'wake_empty_preferred': ('empty_stomach', False),
    'bed_empty_preferred': ('bedtime', False), 'bed_empty_required': ('bedtime', True),
    'gap_preferred': ('', False), 'flexible': ('', False), 'special_time_required': ('', False),
}

def load(p): return json.load(open(p, encoding='utf-8-sig'))

def first_sentence(t, n=260):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    m = re.match(r'(.+?[.!?])(\s|$)', t)
    s = m.group(1) if m else t
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'

def gap_hours(v):
    v = str(v if v is not None else 'default').strip().lower()
    try: return float(v)
    except ValueError: return None      # 'default', 'delta h' -> page default ΔT

def q75(xs):
    xs = sorted(xs)
    if not xs: return STRENGTH_W['moderate']
    k = 0.75 * (len(xs) - 1); f = int(k); c = min(f + 1, len(xs) - 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 4)

def load_params(path):
    """Rule_Parameters sheet from a '## Sheet name:' text export (or a plain CSV)."""
    if not path: return {}
    raw = open(path, encoding='utf-8-sig').read()
    parts = re.split(r'^## Sheet name: (.*)$', raw, flags=re.M)
    body = raw if len(parts) == 1 else dict((parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2))['Rule_Parameters']
    out = {}
    for r in csv.DictReader(io.StringIO(body.strip('\n'))):
        try: rv = float(r['r_pq_final'])
        except (KeyError, ValueError): rv = None
        out[r['rule_id']] = {'r': rv, 'hard': 'hard rule' in (r.get('Forms of Entering Model') or '').lower(),
                             'src': r.get('r_final_source') or ''}
    return out

def load_plain(path):
    if not path: return {}
    out = {}
    for r in csv.DictReader(open(path, encoding='utf-8-sig')):
        if (r.get('plain') or '').strip() and str(r.get('review_ok', '')).strip().lower() != 'no': out[r['rule_id']] = r['plain'].strip()
    return out

def main(d, out, params_path=None, plain_path=None):
    params = load_params(params_path)
    plain = load_plain(plain_path)
    prod_rows = load(f'{d}/product_ingredient_mapping.json')
    mech = load(f'{d}/mechanism_rules.json')
    mmap = load(f'{d}/mechanism_ingredient_map.json')
    eff = load(f'{d}/extra_effect_rules.json')

    products = {}
    for r in prod_rows:
        pid, ing = r.get('canonical_product_id'), r.get('simple_ingredient_id')
        if not pid: continue
        p = products.setdefault(pid, {'i': [], 's': r.get('setting_type') or ''})
        if ing and ing not in p['i']: p['i'].append(ing)
    for p in products.values():
        ctx, req = SETTING_TO_CONTEXT.get(p['s'], ('', False))
        p['c'] = ctx
        if req: p['r'] = 1
        del p['s']
        if not p['c']: del p['c']

    ing2mid = {}
    for r in mmap:
        ing2mid.setdefault(r['ingredient_id'], [])
        if r['mechanism_id'] not in ing2mid[r['ingredient_id']]: ing2mid[r['ingredient_id']].append(r['mechanism_id'])

    texts, tindex, rules = [], {}, []
    def tid(t):
        t = first_sentence(t)
        if t not in tindex: tindex[t] = len(texts); texts.append(t)
        return tindex[t]
    dropped = {'mech_conf': 0, 'eff_conf': 0, 'eff_undefined': 0, 'mech_delta_h': 0}
    pos_w, neg_w = [], []
    for r in mech:
        if str(r.get('evidence_confidence', '')).lower() not in KEEP_CONF: dropped['mech_conf'] += 1; continue
        sign = 1 if r.get('polarity') == 'positive' else -1
        st = str(r.get('strength', 'moderate')).lower()
        pr = params.get(r['rule_id'], {})
        if pr.get('hard'):
            w = 'hard'; src = 'H'; dropped['mech_hard'] = dropped.get('mech_hard', 0) + 1
        elif pr.get('r') and pr.get('src') == 'literature':
            w = round(abs(math.log(pr['r'])), 4); src = 'L'
            if w == 0: dropped['mech_r_equals_1'] = dropped.get('mech_r_equals_1', 0) + 1; continue
            (pos_w if sign > 0 else neg_w).append(w)
        else:
            w = STRENGTH_W.get(st, STRENGTH_W['moderate']); src = 'S'; dropped['mech_strength_default'] = dropped.get('mech_strength_default', 0) + 1
        if str(r.get('time interval', '')).strip().lower() == 'delta h': dropped['mech_delta_h'] += 1
        rules.append(['M', r['from_id'], r['to_id'], sign, w, gap_hours(r.get('time interval')), tid(plain.get(r['rule_id']) or r.get('evidence_text')), r['rule_id'], st[:3], src])
    eff_pos, eff_neg = q75(pos_w), q75(neg_w)
    for r in eff:
        pol = r.get('polarity')
        if pol not in ('positive', 'negative'): dropped['eff_undefined'] += 1; continue
        if str(r.get('Confidence', '')).lower() not in KEEP_CONF: dropped['eff_conf'] += 1; continue
        sg = 1 if pol == 'positive' else -1
        rules.append(['E', r['ingredient_A_id'], r['ingredient_B_id'], sg, eff_pos if sg > 0 else eff_neg, gap_hours(r.get('time interval')), tid(plain.get(r['effect_rule_id']) or r.get('evidence_text')), r['effect_rule_id'], 'eff', 'Q'])

    try: commit = subprocess.check_output(['git', '-C', d, 'rev-parse', '--short', 'HEAD'], text=True).strip()
    except Exception: commit = ''
    outj = {
        'version': 1, 'built_at': datetime.date.today().isoformat(),
        'source': {'repo': 'Zhangxiaohan515/drugscheduler-datasets', 'path': d.split('drugscheduler-datasets/')[-1], 'commit': commit},
        'filters': {'confidence_kept': sorted(KEEP_CONF), 'dropped': dropped},
        'strength_fold_change': STRENGTH_FC,
        'weights': {'minor': STRENGTH_W['minor'], 'moderate': STRENGTH_W['moderate'], 'major': STRENGTH_W['major'],
                    'effect_pos': eff_pos, 'effect_neg': eff_neg, 'context': CONTEXT_W,
                    'mechanism_source': 'per-rule |ln r_pq_final|' if params else 'strength means'},
        'rule_format': ['kind M=mechanism (ids are mechanism ids) | E=effect (ids are ingredient ids)', 'a', 'b', 'sign 1|-1',
                        'weight m = |ln r| (number) or "hard" (must-follow, no weight)', 'min_gap_h or null', 'text index', 'rule id', 'strength label min|mod|maj|eff',
                        'size source: L literature r (fold change = e^(sign*m)), S estimated from strength (median fold change), Q effect rule (no measured size), H must-follow'],
        'texts_source': 'plain-language drafts (review pending)' if plain else 'first sentence of the evidence text',
        'products': products, 'mech_of_ingredient': ing2mid, 'rules': rules, 'texts': texts,
    }
    json.dump(outj, open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f"products {len(products)} | ingredients with mechanisms {len(ing2mid)} | rules {len(rules)} "
          f"(mech {sum(1 for r in rules if r[0]=='M')}, effect {sum(1 for r in rules if r[0]=='E')}) | texts {len(texts)} | "
          f"effect weights +{eff_pos} / -{eff_neg} | dropped {dropped}")

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None, sys.argv[4] if len(sys.argv) > 4 else None)
