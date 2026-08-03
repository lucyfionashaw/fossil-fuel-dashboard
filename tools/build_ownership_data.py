"""Build ownership-data.js for the Who Owns Coal tab.

Pipeline:
 1. Load GEM Global Energy Ownership Tracker (May 2026).
 2. Dedupe parent rows; keep lowest parent per ownership chain (GEM's
    canonical parent) so unit shares sum to ~100.
 3. Classify each parent public vs private: entity type state/state body,
    OR >=50% cumulative government share via the Entity Ownership graph,
    OR curated override list (chains for big Chinese SOEs terminate early).
 4. Host country: join plant units to GCPT map data (name match), mines to
    GCMT map CSV; fallback = immediate project owner registration country.
 5. Owner country: HQ country, else registration country, plus overrides.
 6. Domestic = owner country == host country.
 7. Mines: ownership tracker has no Chinese mines -> supplement China from
    GCMT map CSV with name-classified parents (flagged as estimate).
 8. Emit per-country quadrant totals as JS for client-side aggregation.
"""
import openpyxl, json, re, csv, unicodedata
from collections import defaultdict, Counter

SP = r'C:\Users\lucyf\AppData\Local\Temp\claude\C--Users-lucyf--claude-dashboard\3cdb2c60-0674-45f5-b225-b1da82316d0d\scratchpad'
WB = r'C:\Users\lucyf\Downloads\Global-Energy-Ownership-Tracker-May-2026-V1 (2).xlsx'
OUT = r'C:\Users\lucyf\.claude\dashboard\site\ownership-data.js'

# ---------- curated overrides -------------------------------------------------
# Entities whose GEM ownership chain terminates before reaching the state
# (mostly Chinese SOEs: GEM's Chinese ownership links not updated since 2023).
# Value = country of ultimate control, or None to keep the entity's own country.
STATE_OVERRIDES = {
    # China - central SOEs and their listed arms
    'China Energy Investment': None, 'China Shenhua Energy': None,
    'GD POWER Development': None, 'CHN ENERGY Changyuan Electric Power': None,
    'Guodian Jilin Longhua Thermoelectricity': None, 'Guodian Northeast Electric Power': None,
    'China Huaneng Group': None, 'Huaneng Power International': None,
    'China Huadian': None, 'Huadian Power International': None, 'Huadian Energy': None,
    'China Datang': None, 'Datang International Power Generation': None,
    'Datang Huayin Electric Power': None,
    'State Power Investment': None, 'Shanghai Electric Power': None,
    'China Power International Development': 'China',
    'Cpi Guizhou Jinyuan Group': None, 'SDIC Power Holdings': None,
    'China National Coal Group': None, 'China Coal Energy': None,
    'China Coal Xinji Energy': None, 'Aluminum Corporation of China': None,
    'PetroChina': None, 'China Petrochemical': None, 'China Energy Engineering': None,
    'China Southern Power Grid': None, 'China Cinda Asset Management': None,
    'Industrial and Commercial Bank of China': None, 'China National Tobacco': None,
    'CDB Development Fund': None, 'China Chengtong Holdings Group': None,
    'Baoshan Iron & Steel': None,
    'China Resources Power Holdings': 'China', 'China Resources Power (East)': 'China',
    # China - provincial / municipal SOEs
    'Zhejiang Zheneng Electric Power': None, 'Beijing Jingneng Power': None,
    'Guangdong Electric Power Development': None, 'An Hui Wenergy': None,
    'Jiangsu Guoxin': None, 'Inner Mongolia MengDian HuaNeng Thermal Power': None,
    'Hebei Construction Investment Energy Investment': None,
    'Jinneng Holding Shanxi Electric Power': None, 'Shaanxi ENERGY Investment': None,
    'Guangdong Hanjian Holding': None, 'Shenergy': None, 'Shenzhen Energy Group': None,
    'Henan Yuneng Holdings': None, 'Jiangxi Ganneng': None, 'Hubei Energy Group': None,
    'Fujian Funeng': 'China', 'Jilin Electric Power': None,
    'Jiangsu Xukuang Energy': None, 'Guangzhou Development Group': None,
    'Guangzhou Hengyun Enterprises Holdings': None, 'Qinghai Provincial Investment Group': None,
    'Top Energy Company Ltd.Shanxi': None, 'Guangxi Guiguan Electric Power': None,
    'Yankuang Energy Group': None, 'Huaihe Energy (Group)': None,
    'Gansu ENERGY Chemical': 'China', 'Shanxi Coking Coal Energy Group': None,
    'Shanxi Coal International Energy Group': None, 'Xinjiang Zhongtai Chenical': None,
    'Xinjiang Tianye': None, 'Henan Shenhuo Coal&Power': None,
    'INNER MONGOLIA DIAN TOU ENERGY': None,
    # non-China state-controlled parents the graph misses
    'KEPCO Shanxi International': 'South Korea',   # KEPCO 51% Korean state
    'Tenaga Nasional': 'Malaysia',                 # Khazanah + state funds majority
    'OGK-2': 'Russia',                             # Gazprom Energoholding
    'Inter RAO': 'Russia',                         # state-controlled
    'JSC Uzbekenergo': 'Uzbekistan',
    'Pha Lai Thermal Power': 'Vietnam',            # EVN Genco2 majority
    'EnBW Energie Baden-Württemberg': 'Germany',   # Land BW + OEW ~93%
    # mines
    'Yancoal Australia': 'China',                  # Yankuang / Shandong Energy
}
COUNTRY_OVERRIDES = {  # for entities with no usable country in the data
    'China Hongqiao Group': 'China',   # Cayman-registered, Shandong HQ
    'Malakoff Corporation': 'Malaysia',
    'TSINGSHAN Holding Group': 'China',
    'Dongfang Energy (Hong Kong) International Trading': 'Hong Kong',
    'Chow Tai Fook (Holding)': 'Hong Kong',
}
# dispersed shareholdings: treat as private + domestic
DISPERSED = {'natural person(s)', 'small shareholder(s)', 'member/employee owned',
             'employee shareholder(s)'}

# --- China mines supplement: keyword classification of GCMT parent names ---
# State groups (central + provincial SOEs and their listed arms)
CHINA_STATE_KW = [
    'china energy', 'shenhua', 'jinneng', 'shanxi coking', 'shandong energy',
    'huaneng', 'china coal', "lu'an", 'shaanxi coal and chemical', 'jizhong',
    'huayang', 'spic', 'state power investment', 'longmay', 'pingmei',
    'henan energy', 'kailuan', 'huaibei mining', 'panjiang', 'liaoning energy',
    'wanbei', 'yima coal', 'gansu energy', 'yanchang petroleum', 'xiaolongtan',
    'shenyang coal', 'stateowned', 'state-owned', 'state grid', 'datang',
    'huadian', 'cinda', 'sinopec', 'china national petroleum', 'shenergy',
    'jingneng', 'huaihe energy', 'xuzhou', 'huainan', 'yankuang', 'datong coal',
    'yangquan', 'jincheng anthracite', 'huolinhe', 'shaanxi investment',
    'yuedian', 'guangdong energy', 'mining administration', 'coal geology',
    'aluminum corporation', 'chinalco', 'minmetals', 'xinjiang production',
    'bingtuan', 'city investment', 'urban construction', 'sasac',
    # provincial / municipal SOE groups seen in the GCMT unmatched tail
    'yulin energy', 'lanhua', 'china resources', 'jilin energy investment',
    'sichuan coal', 'longmei', 'water mine', 'economic and trade asset',
    'asset operation', 'industrial and commercial bank', 'qinghai energy',
    'ningxia', 'xinwen', 'feicheng', 'zibo', 'zaozhuang', 'linyi mining',
    'weifang', 'juye', 'heze', 'yancheng', 'coal industry group',
    'energy investment group', 'development and investment', 'guoyuan',
    'guokong', 'guozi', 'city construction', 'railway', 'power generation group',
    'shenhuo', 'liliu', 'bin county', 'beijing energy',
    'hebei construction', 'jining energy', 'inner mongolia energy power',
    'hanjian', 'china guoxin', 'xinzhou asset', 'youser',
]
# Known private groups
CHINA_PRIVATE_KW = [
    'yitai', 'huineng', 'mengtai', 'wintime', 'east hope', 'junzheng',
    'hongqiao', 'weiqiao', 'tbea', 'tebian', 'guanghui', 'xinhu', 'shenglong',
    'elion', 'boyuan', 'yidong', 'manshi', 'joinworld', 'shenda energy',
    'hidili', 'meijin', 'yongtai', 'xingfa', 'sunshine silk road',
    'ulan development', 'shenglihong', 'hengdong', 'xinglong',
    "xin'ao", 'xinao', 'hongfeng',
]
# Stock-market float / residual entries on a listed arm's register — folded
# into the largest named owner (control-based, consistent with the rest of
# the page's treatment of listed companies)
CHINA_FLOAT_KW = ['hkscc', 'others', 'other', 'public shareholders']

STATE_TYPES = {'state', 'state body'}

# global verification pass: entity verdicts (authoritative classification +
# owner country) and asset-level corrections where GEM attributed an asset to
# its mining contractor or a custodian bank instead of the true owner
import os as _os
_tooldir0 = _os.path.dirname(_os.path.abspath(__file__))
GLOBAL_ENTITY = {}   # entity name -> {'cls': 'pub'|'priv', 'country': str}
ASSET_FIX = {}       # normalized asset name -> [{'name','cls','country'}]
def _norm_asset(s):
    s2 = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', ' ', s2.lower()).strip()
if _os.path.exists(_tooldir0 + r'\global_owner_research.json'):
    _g = json.load(open(_tooldir0 + r'\global_owner_research.json', encoding='utf-8'))
    for rec in _g.get('entities', []):
        _cls = {'state': 'pub', 'private': 'priv'}.get(rec.get('verdict'))
        if _cls:
            GLOBAL_ENTITY[rec['entity']] = {'cls': _cls, 'country': rec.get('owner_country') or None}
    for rec in _g.get('asset_corrections', []):
        _cls = {'state': 'pub', 'private': 'priv'}.get(rec.get('verdict'))
        if not _cls: continue
        ASSET_FIX.setdefault(_norm_asset(rec['asset']), []).append(
            {'name': rec.get('true_owner', ''), 'cls': _cls,
             'country': rec.get('owner_country') or None})
    print(f'loaded {len(GLOBAL_ENTITY)} verified entities, '
          f'{len(ASSET_FIX)} asset corrections', flush=True)

def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', ' ', s.lower()).strip()

def clean_path(path):
    if not path: return ()
    s = re.sub(r'\s*\[[0-9.]+%\]', '', str(path))
    return tuple(n.strip() for n in s.split('->') if n.strip())

print('loading workbook...', flush=True)
wb = openpyxl.load_workbook(WB, read_only=True)

ent_type, ent_reg, ent_hq, ent_name = {}, {}, {}, {}
for r in wb['All Entities'].iter_rows(min_row=2, values_only=True):
    ent_type[r[0]] = r[6]; ent_reg[r[0]] = r[10]; ent_hq[r[0]] = r[12]
    ent_name[r[0]] = str(r[2] or r[1] or '').strip()

owners = defaultdict(list)
for r in wb['Entity Ownership'].iter_rows(min_row=2, values_only=True):
    try: s = float(r[4]) / 100.0
    except (TypeError, ValueError): s = None
    owners[r[0]].append((r[2], s))

import sys
sys.setrecursionlimit(10000)
_gov = {}
def gov_share(eid, seen=None):
    if ent_type.get(eid) in STATE_TYPES: return 1.0
    if eid in _gov: return _gov[eid]
    if seen is None: seen = set()
    if eid in seen: return 0.0
    seen = seen | {eid}
    total = 0.0
    for party, s in owners.get(eid, []):
        if s: total += s * gov_share(party, seen)
    total = min(total, 1.0)
    _gov[eid] = total
    return total

def classify(eid):
    """-> 'pub' | 'priv' | 'unk'"""
    name = ent_name.get(eid, '')
    if name in GLOBAL_ENTITY: return GLOBAL_ENTITY[name]['cls']
    if name in STATE_OVERRIDES: return 'pub'
    t = ent_type.get(eid)
    if t in STATE_TYPES: return 'pub'
    if t == 'unknown entity' or name.lower() in ('unknown', ''): return 'unk'
    if name in DISPERSED: return 'priv'
    return 'pub' if gov_share(eid) >= 0.5 else 'priv'

def owner_country(eid):
    name = ent_name.get(eid, '')
    if name in GLOBAL_ENTITY and GLOBAL_ENTITY[name]['country']:
        return GLOBAL_ENTITY[name]['country']
    if name in STATE_OVERRIDES and STATE_OVERRIDES[name]: return STATE_OVERRIDES[name]
    if name in COUNTRY_OVERRIDES: return COUNTRY_OVERRIDES[name]
    c = ent_hq.get(eid) or ent_reg.get(eid)
    return str(c).strip() if c else None

# ---------- host country lookups ---------------------------------------------
recs = json.load(open(SP + r'\gcpt_trackers.json', encoding='utf-8'))
unit_host, plant_host, country_region = {}, {}, {}
for r in recs:
    unit_host[norm(r['plant']) + ' ' + norm(r['unit'])] = r['country']
    plant_host[norm(r['plant'])] = r['country']
    country_region[r['country']] = r['region']
plants_sorted = sorted(plant_host.keys(), key=len, reverse=True)

mine_host = {}
gcmt_rows = []
with open(SP + r'\gcmt_data.csv', encoding='utf-8-sig') as f:
    for row in csv.DictReader(f):
        mine_host[norm(row['project'])] = row['country']
        country_region[row['country']] = row['region']
        gcmt_rows.append(row)
mines_sorted = sorted(mine_host.keys(), key=len, reverse=True)

def host_for_plant(project):
    n = norm(project)
    if n in unit_host: return unit_host[n]
    if n in plant_host: return plant_host[n]
    for p in plants_sorted:
        if n.startswith(p + ' '): return plant_host[p]
    return None

def host_for_mine(project):
    n = norm(project)
    if n in mine_host: return mine_host[n]
    n2 = re.sub(r'\b(coal mine|mine|colliery|project)\b', '', n).strip()
    for m in mines_sorted:
        m2 = re.sub(r'\b(coal mine|mine|colliery|project)\b', '', m).strip()
        if n2 and (m2 == n2 or m.startswith(n2) or n.startswith(m2 + ' ') and len(m2) > 8):
            return mine_host[m]
    return None

# ---------- core aggregation --------------------------------------------------
def aggregate(sheet, host_fn, metric):
    """metric: 'mw' -> col 11; 'mtpa' -> production col 12 else capacity col 11."""
    raw = defaultdict(list); caps = {}; imm_owner = {}
    seen = set()
    for r in wb[sheet].iter_rows(min_row=2, values_only=True):
        if str(r[10] or '').strip().lower() != 'operating': continue
        uid = r[13]
        key = (uid, r[0], r[5], r[6])
        if key in seen: continue
        seen.add(key)
        if metric == 'mw':
            try: cap = float(r[11])
            except (TypeError, ValueError): cap = 0.0
        else:
            cap = 0.0
            for col in (12, 11):
                try: cap = float(r[col]); break
                except (TypeError, ValueError): pass
        caps[uid] = max(caps.get(uid, 0.0), cap)
        imm_owner.setdefault(uid, r[8])
        try: share = float(r[5])
        except (TypeError, ValueError): share = None
        raw[uid].append({'eid': r[0], 'share': share, 'chain': clean_path(r[6]),
                         'project': r[4]})
    out = defaultdict(lambda: defaultdict(float))
    stats = {'units': 0, 'cap': 0.0, 'host_miss': 0.0, 'host_fallback': 0.0}
    def asset_fix_for(project):
        n = _norm_asset(project)
        if n in ASSET_FIX: return ASSET_FIX[n]
        n2 = _norm_asset(re.sub(r'\s+(Unit|unit|Phase|phase)\s+\S+.*$', '', str(project)))
        return ASSET_FIX.get(n2)

    for uid, rows in raw.items():
        chains = [row['chain'] for row in rows]
        keep = [row for row in rows if not any(
            b != row['chain'] and len(b) < len(row['chain'])
            and row['chain'][-len(b):] == b for b in chains)]
        cap = caps[uid]
        stats['units'] += 1; stats['cap'] += cap
        host = host_fn(keep[0]['project'])
        if not host:
            imm = imm_owner.get(uid)
            host = ent_reg.get(imm) or ent_hq.get(imm)
            if host: host = str(host).strip(); stats['host_fallback'] += cap
        if not host:
            stats['host_miss'] += cap
            continue
        fix = asset_fix_for(keep[0]['project'])
        if fix:
            # verified correction: GEM attributed this asset to a contractor
            # or custodian — replace its owner rows with the true owner(s)
            c = out[host]
            stats['fixed'] = stats.get('fixed', 0.0) + cap
            for f in fix:
                v = cap / len(fix)
                dom = (f['country'] == host) if f['country'] else True
                qk = f['cls'] + ('_dom' if dom else '_for')
                c[qk] += v
                c.setdefault('_owners', {}).setdefault(qk, defaultdict(float))[f['name'].split('(')[0].strip()] += v
                if not dom and f['country']:
                    c.setdefault('_foreign', defaultdict(float))
                    c['_foreign'][f['country']] += v
            continue
        known = [r_ for r_ in keep if r_['share'] is not None]
        missing = [r_ for r_ in keep if r_['share'] is None]
        ksum = sum(r_['share'] for r_ in known)
        scale = 100.0 / ksum if ksum > 101 and not missing else 1.0
        rem = max(0.0, 100.0 - ksum * scale)
        mshare = rem / len(missing) if missing else 0.0
        c = out[host]
        for r_ in keep:
            s = (r_['share'] * scale if r_['share'] is not None else mshare) / 100.0
            v = cap * s
            cls = classify(r_['eid'])
            if cls == 'unk':
                c['unk'] += v; continue
            name = ent_name.get(r_['eid'], '')
            oc = owner_country(r_['eid'])
            if name in DISPERSED: dom = True
            elif not oc: c['unk'] += v; continue
            else: dom = (oc == host) or (oc == 'Hong Kong' and host == 'Hong Kong')
            qk = ('pub_' if cls == 'pub' else 'priv_') + ('dom' if dom else 'for')
            c[qk] += v
            c.setdefault('_owners', {}).setdefault(qk, defaultdict(float))[name] += v
            if not dom and oc:
                c.setdefault('_foreign', defaultdict(float))
                c['_foreign'][oc] += v
        if not missing and ksum * scale < 99:
            c['unk'] += cap * (99 - ksum * scale) / 100.0 if False else cap * max(0.0, 100 - ksum * scale) / 100.0
    return out, stats

print('aggregating plants...', flush=True)
plants, pstats = aggregate('Coal Plant Ownership', host_for_plant, 'mw')
print('plant stats:', pstats, flush=True)
print('aggregating mines...', flush=True)
mines, mstats = aggregate('Coal Mine Ownership', host_for_mine, 'mtpa')
print('mine stats:', mstats, flush=True)

# ---------- small mines missing from the ownership tracker --------------------
# The official GCMT workbook (May 2026, ex-China) lists parent entity IDs for
# every mine; ~2,300 small operating mines (~290 Mtpa) are absent from the
# ownership tracker sheet. Classify them through the same machinery.
GCMT_XLSX = r'C:\Users\lucyf\Downloads\Global Coal Mine Tracker, May 2026__.xlsx'
own_mine_ids = {str(r[13]) for r in wb['Coal Mine Ownership'].iter_rows(min_row=2, values_only=True)
                if str(r[10] or '').strip().lower() == 'operating'}
if _os.path.exists(GCMT_XLSX):
    gcx = openpyxl.load_workbook(GCMT_XLSX, read_only=True)
    added_n = 0; added_mtpa = 0.0
    for r in gcx['Non-closed mines'].iter_rows(min_row=2, values_only=True):
        if str(r[9] or '').strip().lower() != 'operating': continue
        if str(r[0]) in own_mine_ids: continue
        host = str(r[2] or '').strip()
        if not host or host == 'China': continue
        val = 0.0
        for col in (20, 19):
            try: val = float(r[col]); break
            except (TypeError, ValueError): pass
        if val <= 0: continue
        pairs = re.findall(r'(E\d+)(?:\s*\[([0-9.]+)%\])?', str(r[17] or ''))
        c = mines[host]
        if not pairs:
            c['unk'] += val
        else:
            known = sum(float(p) for _, p in pairs if p)
            miss = [1 for _, p in pairs if not p]
            fill = max(0.0, 100.0 - known) / len(miss) if miss else 0.0
            for eid, p in pairs:
                share = (float(p) if p else fill) / 100.0
                v = val * share
                name = ent_name.get(eid, '')
                if name in GLOBAL_ENTITY:
                    cls = GLOBAL_ENTITY[name]['cls']
                elif eid in ent_name:
                    cls = classify(eid)
                else:
                    c['unk'] += v; continue
                if cls == 'unk':
                    c['unk'] += v; continue
                oc = owner_country(eid) if eid in ent_name else (GLOBAL_ENTITY.get(name, {}).get('country'))
                if name in DISPERSED: dom = True
                elif not oc: c['unk'] += v; continue
                else: dom = (oc == host)
                qk = ('pub_' if cls == 'pub' else 'priv_') + ('dom' if dom else 'for')
                c[qk] += v
                c.setdefault('_owners', {}).setdefault(qk, defaultdict(float))[name or eid] += v
                if not dom and oc:
                    c.setdefault('_foreign', defaultdict(float))
                    c['_foreign'][oc] += v
        added_n += 1; added_mtpa += val
    print(f'GCMT small-mine extension: added {added_n} mines, {added_mtpa:,.0f} Mtpa', flush=True)

# ---------- China mines supplement from GCMT map data -------------------------
covered_mine_countries = {c for c, v in mines.items()
                          if sum(v[k] for k in ('pub_dom', 'pub_for', 'priv_dom', 'priv_for', 'unk')) > 0}

def parse_cn_parents(s):
    """'A (69%), B 17%, Others (14%)' -> [(name, frac)] summing to 1."""
    parts = [p.strip() for p in str(s or '').split(',') if p.strip()]
    owners = []
    for p in parts:
        m = re.match(r'^(.*?)\s*\(?([\d.]+)\s*%\)?$', p)
        if m: owners.append([m.group(1).strip(' ('), float(m.group(2))])
        else: owners.append([p, None])
    if not owners: return []
    if all(o[1] is None for o in owners):
        for o in owners: o[1] = 100.0 / len(owners)
    else:
        known = sum(o[1] for o in owners if o[1] is not None)
        n_miss = sum(1 for o in owners if o[1] is None)
        fill = max(0.0, 100.0 - known) / n_miss if n_miss else 0.0
        for o in owners:
            if o[1] is None: o[1] = fill
    # fold stock-market float into the largest named owner (control basis)
    def is_float(name):
        n = name.lower().strip()
        return n in ('other', 'others') or 'hkscc' in n or 'public sharehold' in n
    named = [o for o in owners if not is_float(o[0])]
    floated = sum(o[1] for o in owners if is_float(o[0]))
    if not named: return [['dispersed', 100.0 / 100]]
    named.sort(key=lambda o: -o[1])
    named[0][1] += floated
    tot = sum(o[1] for o in named)
    return [[o[0], o[1] / tot] for o in named]

# per-entity research results (state/private/unknown with evidence + source),
# built by web research over gem.wiki and public records — see the files
import os
_tooldir = os.path.dirname(os.path.abspath(__file__))
CHINA_RESEARCHED = {}
if os.path.exists(_tooldir + r'\china_owner_research.json'):
    for rec in json.load(open(_tooldir + r'\china_owner_research.json', encoding='utf-8')):
        cls = {'state': 'pub', 'private': 'priv'}.get(rec.get('classification'))
        if cls: CHINA_RESEARCHED[rec['parent']] = cls
print(f'loaded {len(CHINA_RESEARCHED)} researched China owner classifications', flush=True)

def classify_cn(name):
    n = name.lower().replace('’', "'").replace('‘', "'")
    if n == 'dispersed': return 'priv'
    if any(k in n for k in CHINA_PRIVATE_KW): return 'priv'
    if any(k in n for k in CHINA_STATE_KW): return 'pub'
    if name in CHINA_RESEARCHED: return CHINA_RESEARCHED[name]
    if name in GLOBAL_ENTITY: return GLOBAL_ENTITY[name]['cls']
    return None  # unmatched

china = defaultdict(float)
china_owners = {}
n_ch = 0; assumed = 0.0; unmatched = Counter()
for row in gcmt_rows:
    if row['country'] != 'China' or row['status'].strip().lower() != 'operating': continue
    try: outp = float(row['output'])
    except (TypeError, ValueError): continue
    n_ch += 1
    for name, frac in parse_cn_parents(row['parent']):
        cls = classify_cn(name)
        if cls is None:
            # honest residual: county vehicles vs private operators can't be
            # told apart by name — goes to the unknown bucket, not to state
            china['unk'] += outp * frac
            assumed += outp * frac
            unmatched[name] += outp * frac
        else:
            qk = 'pub_dom' if cls == 'pub' else 'priv_dom'
            china[qk] += outp * frac
            china_owners.setdefault(qk, defaultdict(float))[name] += outp * frac
tot_cn = china['pub_dom'] + china['priv_dom'] + china['unk']
china['_owners'] = china_owners
print(f'China mines supplement: {n_ch} mines, {china["pub_dom"]:.0f} Mtpa state, '
      f'{china["priv_dom"]:.0f} Mtpa private, {china["unk"]:.0f} Mtpa unknown '
      f'({100*assumed/tot_cn:.1f}%)', flush=True)
print('top unmatched parents:', [(n[:45], round(v,1)) for n, v in unmatched.most_common(15)], flush=True)
mines['China'] = china

# other countries in GCMT map but absent from ownership mines (reported only)
gcmt_by_country = defaultdict(float)
for row in gcmt_rows:
    if row['status'].strip().lower() != 'operating': continue
    try: gcmt_by_country[row['country']] += float(row['output'])
    except (TypeError, ValueError): pass
gaps = {c: round(v, 1) for c, v in sorted(gcmt_by_country.items(), key=lambda x: -x[1])
        if c not in covered_mine_countries and c != 'China' and v > 5}
print('mine coverage gaps (Mtpa, not in ownership data):', gaps, flush=True)

# ---------- region mapping ----------------------------------------------------
MANUAL_REGION = {'Hong Kong': 'Asia', 'Taiwan': 'Asia', 'North Korea': 'Asia',
                 'Kosovo': 'Europe', 'Türkiye': 'Europe'}
country_region.update({k: v for k, v in MANUAL_REGION.items() if k not in country_region})

# ---------- emit --------------------------------------------------------------
def pack(agg):
    res = {}
    for c, v in agg.items():
        entry = {k: round(v.get(k, 0.0), 2)
                 for k in ('pub_dom', 'pub_for', 'priv_dom', 'priv_for', 'unk')}
        if sum(entry.values()) <= 0: continue
        f = v.get('_foreign')
        if f:
            top = sorted(f.items(), key=lambda x: -x[1])[:5]
            entry['foreign_from'] = [[k, round(x, 1)] for k, x in top]
        ow = v.get('_owners')
        if ow:
            entry['owners'] = {}
            for qk, counts in ow.items():
                top = sorted(counts.items(), key=lambda x: -x[1])[:12]
                rest = sum(counts.values()) - sum(x for _, x in top)
                lst = [[n, round(x, 1)] for n, x in top]
                if rest > 0.05: lst.append(['(others)', round(rest, 1)])
                entry['owners'][qk] = lst
        res[c] = entry
    return res

data = {
    'plants': pack(plants),
    'mines': pack(mines),
    'regions': {c: country_region.get(c, 'Other') for c in
                set(list(plants.keys()) + list(mines.keys()))},
    'meta': {
        'plants_unit': 'MW', 'mines_unit': 'Mtpa',
        'source': 'Global Energy Monitor, Global Energy Ownership Tracker (May 2026); '
                  'Global Coal Plant Tracker (Jan 2026); Global Coal Mine Tracker (May 2026)',
        'china_mines_estimated': True,
        'mine_gaps_mtpa': gaps,
        # official production totals (Mt, 2024) for tracker-coverage disclosure;
        # GEM's mine tracker only includes large mines (~>=1 Mtpa)
        'production_ref': {'China': 4760, 'India': 1000, 'World': 9000},
        'production_ref_note': 'China: NBS 2024; India: Ministry of Coal FY2024-25; World: ~IEA estimate 2024',
    },
}
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('// Generated by build_ownership_data.py — GEM Global Energy Ownership '
            'Tracker (May 2026)\n// See ownership.html methodology notes. '
            'CC BY 4.0 Global Energy Monitor.\nconst OWNERSHIP_DATA = ')
    json.dump(data, f, indent=1)
    f.write(';\n')

def summarize(agg, label, unitdiv, unit):
    tot = defaultdict(float)
    for c, v in agg.items():
        for k in ('pub_dom', 'pub_for', 'priv_dom', 'priv_for', 'unk'):
            tot[k] += v.get(k, 0.0)
    T = sum(tot.values())
    print(f'== WORLD {label} (total {T/unitdiv:,.0f} {unit}):')
    for k in ('pub_dom', 'pub_for', 'priv_dom', 'priv_for', 'unk'):
        print(f'   {k:9s} {tot[k]/unitdiv:8,.0f} {unit}  {100*tot[k]/T:5.1f}%')
summarize(plants, 'PLANTS', 1000, 'GW')
summarize(mines, 'MINES', 1, 'Mtpa')
print('written', OUT)
