"""Draft a plain-language sentence for every rule, for human review.

Usage: python3 draft_plain_rules.py <dataset_dir> <rule_parameters_sheet> <out.csv>
The direction (more or less of the affected item) comes from r_pq_final where there is one,
the wording from the mechanism type. Every line is a DRAFT: the `plain` column is meant to be
read and corrected, then fed back to build_stack_rules.py (4th argument).
"""
import csv, io, json, re, sys

def load(p): return json.load(open(p, encoding='utf-8-sig'))

def sheet(path):
    raw = open(path, encoding='utf-8-sig').read()
    parts = re.split(r'^## Sheet name: (.*)$', raw, flags=re.M)
    body = raw if len(parts) == 1 else dict((parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2))['Rule_Parameters']
    return {r['rule_id']: r for r in csv.DictReader(io.StringIO(body.strip('\n')))}

NAMES = {  # data names -> what a consumer calls them
    'cholecalciferol': 'vitamin D3', 'cholecalciferol. vitamin d3': 'vitamin D3', 'ergocalciferol': 'vitamin D2',
    'thyroid hormone replacement': 'thyroid medicine (levothyroxine)', 'lipid carrier': 'a product or meal with fat (such as fish oil)',
    'ascorbate': 'vitamin C', 'retinoids': 'vitamin A', 'alpha-tocopherol': 'vitamin E', 'cobalamin': 'vitamin B12',
    'cyanocobalamin': 'vitamin B12 (cyanocobalamin)', 'hydroxocobalamin': 'vitamin B12 (hydroxocobalamin)',
    'pyridoxine hcl': 'vitamin B6', 'vitamin b6 active pool': 'vitamin B6', 'riboflavin': 'vitamin B2 (riboflavin)',
    'coq10 redox pool': 'CoQ10', 'nad+ pool': 'NAD+', 'choline donor pool': 'choline', 'milk powder': 'milk or dairy',
    'coffea arabica extract': 'coffee', 'branched-chain amino acid pool': 'BCAAs', 'live non-spore-forming bacterial probiotics': 'probiotics',
    'systemic/oral antibacterial antibiotic class': 'antibiotics', 'azole antifungal class': 'azole antifungal medicines',
    'myrosinase enzyme activity': 'myrosinase', 'phytase enzyme activity': 'phytase', 'gut microbiota': 'probiotics and gut bacteria',
    'trimethylglycine': 'TMG (trimethylglycine)', 'tmg': 'TMG', 'enzyme-inducing antiepileptic': 'some seizure medicines (carbamazepine, phenytoin, phenobarbital)',
    'magnesium l-threonate, magtein': 'magnesium L-threonate', 'monacolin k, red yeast rice': 'red yeast rice', 'niagen': 'nicotinamide riboside (Niagen)',
    'cinnamon organic': 'cinnamon', 'concentrated antimicrobial botanical extracts': 'strong antimicrobial herbal extracts',
    'map prebiotic precursors': 'prebiotic fiber', 'adsorbent binder': 'activated charcoal or other binders', 'generic fiber': 'fiber supplements',
    'psyllium husk soluble fiber': 'psyllium fiber', 'soy food': 'soy foods', 'fluoroquinolone': 'quinolone antibiotics (e.g. ciprofloxacin)',
    'proton-pump inhibitor': 'acid-reducing medicines (PPIs such as omeprazole)', 'h2-receptor antagonist': 'acid-reducing medicines (such as famotidine)',
    'l-dopa': 'levodopa (L-DOPA)', 'ellagic acid': 'ellagic acid', 'calcium ascorbate': 'calcium ascorbate (vitamin C)',
}
KEEP_CAPS = {'St', 'American', 'Bacillus', 'Lactobacillus', 'Saccharomyces', 'Bifidobacterium', 'Pediococcus', 'Lacticaseibacillus', 'BetaVia', 'Schisandra'}
SINGULAR_S = {'coagulans', 'boulardii', 'citrus', 'gas', 'lens', 'tetracyclines'}

def short(name):
    n = str(name or '').strip()
    k = n.lower()
    if k in NAMES: return NAMES[k]
    m = re.search(r',\s*(Vitamin [A-Z0-9]+)', n)
    if m: n = m.group(1)
    else: n = re.split(r'\s+/\s+|\s*\(', n)[0].strip() or n
    if n.lower() in NAMES: return NAMES[n.lower()]
    w = n.split(' ')
    # lower-case ordinary nouns ("Calcium" -> "calcium"); keep names with inner capitals (CoQ10, L-DOPA, NMN) and genera
    if w[0] not in KEEP_CAPS and not re.match(r'^[A-Z]-', w[0]) and re.fullmatch(r'[A-Z][a-z\-]+', w[0]) and all(not re.search(r'[A-Z]', x) or re.fullmatch(r'[A-Z0-9]{1,3}', x) for x in w[1:]):
        n = n[0].lower() + n[1:]
    return n

def plural(n):
    last = re.sub(r'\(.*?\)', '', n).strip().split(' ')[-1].lower()
    return last.endswith('s') and not last.endswith(('us', 'ss', 'is')) and last not in SINGULAR_S and not n.startswith('a ')

def v(n, third, base): return base if plural(n) else third   # verb agreement with the subject n
def be(n): return 'are' if plural(n) else 'is'
def cap(t): return t[:1].upper() + t[1:]

def gap_text(val, neg):
    raw = str(val if val is not None else '').strip()
    if not neg or raw.lower() in ('', 'default', 'delta h'): return ''
    try: h = float(raw)
    except ValueError:
        return f' Space them out ({raw.replace("-", "–")}).' if re.search(r'\d', raw) else ''
    if h <= 0: return ''
    return f' Keep them at least {h:g} hour{"" if h == 1 else "s"} apart.'

# Rule-specific wording where the mechanism-type template would say the wrong thing.
OVERRIDES = {
    'MEC-017': 'Zinc is needed by the gut enzymes that absorb folate, so too little zinc can mean less folate is absorbed.',
    'MEC-019': 'Vitamin B6 may help magnesium get into cells.',
    'MEC-026': 'High doses of vitamin E can block how vitamin K works in the body.',
    'MEC-027': 'High doses of vitamin E can block how vitamin K works in the body.',
    'MEC-105': 'High doses of vitamin E can block how vitamin K works in the body.',
    'MEC-043': 'Geranylgeraniol is a building block the body uses to make its own CoQ10.',
    'MEC-109': 'NMN uses up methyl groups in the body, and TMG helps replace them, so the two are often taken together.',
    'MEC-110': 'Nicotinamide riboside uses up methyl groups in the body, and TMG helps replace them, so the two are often taken together.',
    'MEC-111': 'High doses of niacinamide use up methyl groups in the body, and TMG helps replace them.',
    'MEC-163': 'Gut bacteria turn ellagic acid into urolithin A.',
    'MEC-164': 'The body turns NMN into NAD+, so NMN raises NAD+ levels.',
    'MEC-165': 'The body turns nicotinamide riboside into NAD+, so it raises NAD+ levels.',
    'MEC-166': 'The body turns niacinamide into NAD+, so it raises NAD+ levels.',
    'MEC-174': 'The body uses D-ribose to rebuild ATP, the energy molecule in cells.',
    'MEC-177': 'Gut bacteria turn pomegranate ellagitannins into urolithin A.',
    'MEC-199': 'Bacillus coagulans helps the gut digest protein, so more of the collagen peptides is absorbed.',
    'MEC-200': 'The body turns malate into oxaloacetate.',
    'MEC-339': 'Tirzepatide slows how fast the stomach empties, so acetaminophen is absorbed more slowly at first.',
    'MEC-340': 'Tirzepatide slows how fast the stomach empties, so less of the ethinyl estradiol in the pill is absorbed.',
    'MEC-355': 'Milk can dissolve the coating of bisacodyl tablets too early, which can upset the stomach.',
    'MEC-356': 'Antacids can dissolve the coating of bisacodyl tablets too early, which can upset the stomach.',
    'MEC-357': 'Acid-reducing medicines can dissolve the coating of bisacodyl tablets too early, which can upset the stomach.',
    'MEC-386': 'Vitamin C makes the urine more acidic, so the kidneys clear amphetamine faster and less stays in the body.',
    'MEC-387': 'Vitamin C makes the urine more acidic, so the kidneys clear lisdexamfetamine faster and less stays in the body.',
    'MEC-475': 'Antibiotics can kill the live bacteria in a probiotic taken at the same time.',
    'MEC-476': 'Antifungal medicines kill Saccharomyces boulardii, which is a live yeast.',
    'MEC-482': 'Vitamin C keeps iron in a form the gut absorbs more easily.',
    'MEC-491': 'Phytase breaks down phytate in food, so more iron is absorbed.',
}

def mech_sentence(rid, t, A, B, pol, r, hard):
    t = (t or '').lower(); more = (r is not None and r > 1); less = (r is not None and r < 1)
    if rid in OVERRIDES: return OVERRIDES[rid]
    if hard:
        return f'Taken together, {A} can change the amount or effect of {B} in a way that may cause harm. Check with a pharmacist or doctor before combining them.'
    if 'levodopa' in B and ('transporter' in t or 'bbb' in t):
        return f'{A} {v(A,"competes","compete")} with levodopa to get into the brain, so levodopa works less well.'
    if 'complexation' in t:
        return f'{A} {v(A,"binds","bind")} {B} in the gut, so less {B} {be(B)} absorbed when they are taken together.' if pol == 'negative' else f'{A} {v(A,"helps","help")} the gut absorb more {B}.'
    if 'gi ph' in t:
        return f'{A} {v(A,"changes","change")} stomach acidity, and {B} {be(B)} absorbed less well as a result.' if pol == 'negative' else f'{A} {v(A,"gives","give")} {B} the stomach acidity it needs, so more is absorbed.'
    if 'motility' in t:
        return f'{A} {v(A,"changes","change")} how fast things move through the gut, so {B} {be(B)} absorbed less completely.'
    if 'transporter up-regulation' in t:
        return f'{A} {v(A,"helps","help")} the gut make more of the carriers that absorb {B}.'
    if 'transporter/enzyme inhibition' in t and t.startswith('absorption'):
        return f'{A} and {B} use the same way into the body, so {A} {v(A,"lets","let")} less {B} in.' if pol == 'negative' else f'{A} {v(A,"blocks","block")} a gut pump or enzyme that limits {B}, so more is absorbed.'
    if 'microflora' in t:
        if A.startswith('probiotics and gut bacteria'): return f'Gut bacteria turn {B} into forms the body absorbs more easily.'
        return f'{A} {v(A,"supports","support")} gut bacteria that help the body take in {B}.' if pol == 'positive' else f'{A} {v(A,"changes","change")} the gut bacteria in a way that lowers how much {B} is taken in.'
    if 'malabsorption' in t:
        return f'{A} {v(A,"interferes","interfere")} with how the gut absorbs {B}, so less {B} {be(B)} taken in.'
    if 'lipid solubilization' in t:
        return f'{cap(B)} {v(B,"dissolves","dissolve")} in fat, so taking {"them" if plural(B) else "it"} with {A} helps the gut absorb more.'
    if 'micellar' in t:
        return f'{A} and {B} compete for the same fat droplets in the gut, so less {B} {be(B)} absorbed.'
    if 'pre-absorptive degradation' in t:
        return f'{A} {v(A,"breaks","break")} down {B} in the gut before it can be absorbed.'
    if 'permeability' in t:
        return f'{A} {v(A,"helps","help")} more {B} pass through the gut wall.'
    if 'pre-systemic' in t:
        return f'{A} {v(A,"helps","help")} turn {B} into a form the body can absorb and use.'
    if 'cyp' in t or 'ugt' in t or ('metabolism' in t and 'transporter' in t):
        if more: return f'{A} {v(A,"slows","slow")} how fast the body clears {B}, so more {B} stays in the body.'
        if less: return f'{A} {v(A,"speeds","speed")} up how fast the body clears {B}, so less {B} stays in the body.'
        return f'{A} {v(A,"changes","change")} how fast the body clears {B}.'
    if 'cofactor' in t or 'precursor' in t or 'recycling' in t:
        if t.startswith('pd'): return f'{A} {v(A,"is","are")} needed for {B} to do {"their" if plural(B) else "its"} job in the body, so they work better together.'
        return f'{A} {v(A,"helps","help")} the body turn {B} into {"their" if plural(B) else "its"} active form or reuse {"them" if plural(B) else "it"}.' if pol == 'positive' else f'{A} {v(A,"uses","use")} up or {v(A,"blocks","block")} a step {B} {v(B,"relies","rely")} on, so {B} {v(B,"works","work")} less well.'
    if 'microbiota' in t:
        if pol == 'positive': return f'{A} {v(A,"feeds","feed")} the helpful bacteria in the gut, so {"they pair" if plural(A) else "it pairs"} well with probiotics.'
        return f'{A} can kill gut bacteria, including the live bacteria in probiotics, so keep {"them" if plural(A) else "it"} apart from probiotics.'
    if 'chelation' in t:
        return f'{A} {v(A,"binds","bind")} {B} and {v(A,"carries","carry")} it out of the body.'
    if 'enterohepatic' in t:
        return f'{A} {v(A,"binds","bind")} {B} in the gut, so it leaves the body instead of being reabsorbed.'
    if t.startswith('excretion'):
        if more: return f'{A} {v(A,"makes","make")} the kidneys clear {B} more slowly, so more {B} stays in the body.'
        if less: return f'{A} {v(A,"makes","make")} the kidneys clear {B} faster, so less {B} stays in the body.'
        return f'{A} {v(A,"changes","change")} how the kidneys clear {B}.'
    if 'bbb' in t:
        return f'{A} and {B} compete to get into the brain, so less {B} gets there.'
    if t.startswith('distribution'):
        return f'{A} {v(A,"changes","change")} how {B} moves into the body\'s tissues.'
    if t.startswith('pd'):
        return f'{A} and {B} work on the same process in the body, so together they support it better.' if pol == 'positive' else f'{A} and {B} work on the same process in the body and can get in each other\'s way.'
    if t.startswith('absorption'):
        return f'{A} {v(A,"lowers","lower")} how much {B} the gut absorbs when they are taken together.' if pol == 'negative' else f'{A} {v(A,"helps","help")} the gut absorb more {B}.'
    if less: return f'Taken together, {A} {v(A,"lowers","lower")} how much {B} the body takes in; the exact reason is not settled.'
    if more: return f'Taken together, {A} {v(A,"raises","raise")} how much {B} the body takes in; the exact reason is not settled.'
    return f'{A} and {B} affect each other when taken together.' if pol == 'negative' else f'{A} and {B} work better together.'

OUT1 = re.compile(r'(?:improvements? in|improved|more favorable|favorable|supportive|better)\s+([a-z0-9 ,/\-]+?\s+(?:biomarker\s+outcomes|biomarkers?\s+outcomes|outcomes|biomarkers|markers|profiles|status|scores))\b', re.I)
OUT2 = re.compile(r'associated with\s+([a-z0-9 ,/\-]+?\s+outcomes)\b', re.I)

def once_paren(text):
    """Keep '(…)' only at the first mention of a name: 'thyroid medicine (levothyroxine) … thyroid medicine'."""
    for full in [x for x in NAMES.values() if '(' in x]:
        i = text.lower().find(full.lower())
        if i >= 0:
            base = full.split(' (')[0]; j = i + len(full)
            text = text[:j] + re.sub(re.escape(full), base, text[j:], flags=re.I)
    return text

def effect_sentence(A, B, pol, ev):
    if pol == 'negative':
        return f'{A} and {B} act against each other in the body, so one can weaken the other.', ''
    m = OUT1.search(str(ev or '')) or OUT2.search(str(ev or ''))
    if m:
        what = re.sub(r'\s+', ' ', m.group(1)).strip(' ,')
        if 3 <= len(what) <= 80 and not re.search(r'\b(the|this|that|host-level|feature|reduced|lower)\b', what, re.I):
            return f'In studies, taking {A} and {B} together is linked to improvements in {what}.', ''
    return f'{A} and {B} support the same effect in the body, so they work better as a pair.', 'generic effect wording'

def main(d, params_path, out):
    P = sheet(params_path)
    rows = []
    for r in load(f'{d}/mechanism_rules.json'):
        p = P.get(r['rule_id'], {})
        try: rv = float(p.get('r_pq_final'))
        except (TypeError, ValueError): rv = None
        hard = 'hard rule' in (p.get('Forms of Entering Model') or '').lower()
        A = short(p.get('from') or r.get('from_mechanism_name')); B = short(p.get('to') or r.get('to_mechanism_name'))
        mt = p.get('Mechanism_type') or r.get('mechanism_type') or ''
        plain = once_paren(cap(mech_sentence(r['rule_id'], mt, A, B, r.get('polarity'), rv, hard)) + gap_text(r.get('time interval'), r.get('polarity') == 'negative'))
        flag = 'rule-specific wording' if r['rule_id'] in OVERRIDES else ('type unclear' if mt.lower().startswith('unclear') or not mt else '')
        rows.append({'rule_id': r['rule_id'], 'kind': 'mechanism', 'from': A, 'to': B, 'polarity': r.get('polarity'),
                     'mechanism_type': mt, 'r': '' if rv is None else rv, 'must_follow': 'yes' if hard else '',
                     'confidence': r.get('evidence_confidence'), 'time_interval': r.get('time interval'),
                     'evidence_first_sentence': re.split(r'(?<=[.!?])\s', str(r.get('evidence_text') or '').strip())[0][:300],
                     'plain': plain, 'draft_note': flag, 'review_ok': '', 'review_note': ''})
    for r in load(f'{d}/extra_effect_rules.json'):
        pol = r.get('polarity')
        if pol not in ('positive', 'negative'): continue
        A, B = short(r.get('ingredient_A_name')), short(r.get('ingredient_B_name'))
        sent, flag = effect_sentence(A, B, pol, r.get('evidence_text'))
        plain = cap(sent) + gap_text(r.get('time interval'), pol == 'negative')
        rows.append({'rule_id': r['effect_rule_id'], 'kind': 'effect', 'from': A, 'to': B, 'polarity': pol, 'mechanism_type': '',
                     'r': '', 'must_follow': '', 'confidence': r.get('Confidence'), 'time_interval': r.get('time interval'),
                     'evidence_first_sentence': re.split(r'(?<=[.!?])\s', str(r.get('evidence_text') or '').strip())[0][:300],
                     'plain': plain, 'draft_note': flag, 'review_ok': '', 'review_note': ''})
    with open(out, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(len(rows), 'rules drafted ->', out)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
