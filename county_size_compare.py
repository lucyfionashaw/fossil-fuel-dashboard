import csv, statistics as st

# land area (sq mi) from Census Gazetteer
area = {}
stusps = {}
with open('gaz/2023_Gaz_counties_national.txt', encoding='latin-1') as f:
    r = csv.DictReader(f, delimiter='\t')
    for row in r:
        k = {x.strip(): row[x] for x in row}
        fips = k['GEOID'].zfill(5)
        area[fips] = float(k['ALAND_SQMI'])
        stusps[fips] = k['USPS']

# population 2023 from PEP
pop = {}
with open('pop.csv', encoding='latin-1') as f:
    r = csv.DictReader(f)
    for row in r:
        if row['SUMLEV'] != '050':
            continue
        fips = row['STATE'].zfill(2) + row['COUNTY'].zfill(3)
        pop[fips] = int(row['POPESTIMATE2023'])

# group by state
from collections import defaultdict
byst = defaultdict(list)
for fips in area:
    if fips in pop:
        byst[stusps[fips]].append((pop[fips], area[fips]))

def summ(rows):
    ps = [p for p, a in rows]; as_ = [a for p, a in rows]
    return len(rows), round(st.mean(ps)), round(st.median(ps)), round(st.mean(as_)), round(st.median(as_))

order = ['KY', 'WV', 'WY', 'PA', 'MT', 'ND', 'VA', 'GA', 'TX', 'NY', 'CA', 'AK']
print(f'{"state":6}{"#cty":>6}{"mean pop":>10}{"med pop":>9}{"mean mi2":>10}{"med mi2":>9}')
for s in order:
    n, mp, mdp, ma, mda = summ(byst[s])
    print(f'{s:6}{n:>6}{mp:>10,}{mdp:>9,}{ma:>10,}{mda:>9,}')

allrows = [x for s in byst for x in byst[s]]
n, mp, mdp, ma, mda = summ(allrows)
print(f'{"US":6}{n:>6}{mp:>10,}{mdp:>9,}{ma:>10,}{mda:>9,}')
