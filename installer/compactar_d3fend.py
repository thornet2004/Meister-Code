"""Faz ``ciber/d3fend.json.gz`` a partir dos ficheiros oficiais do MITRE D3FEND (0.7.77).

    python installer/compactar_d3fend.py <pasta com d3fend.csv, d3fend.json e d3fend-full-mappings.csv> <versão>

Os três vêm de https://d3fend.mitre.org/ontologies/d3fend/<versão>/. Ficam as defesas, as técnicas ATT&CK (T…) e as fraquezas
CWE; ficam de fora as SPARTA (espaço) e as ATLAS (inteligência artificial), que têm licenças próprias. O resultado é sempre
igual para as mesmas entradas."""
import csv
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

NAMES = ('d3fend.csv', 'd3fend.json', 'd3fend-full-mappings.csv')


def as_list(value):
    return [] if value is None else value if isinstance(value, list) else [value]


def first(value):
    return str(as_list(value)[0]) if as_list(value) else ''


def clean(text):
    text = re.sub(r'\(Citation:[^)]*\)', '', first(text))
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'</?code>', '`', text)
    return re.sub(r'[ \t]+', ' ', text).strip()


def build(folder, version):
    folder = Path(folder)
    graph = json.loads((folder / 'd3fend.json').read_text(encoding='utf-8'))['@graph']
    nodes = {n['@id']: n for n in graph if '@id' in n}
    ident = lambda iri: iri.rsplit('#', 1)[-1]  # noqa: E731
    with open(folder / 'd3fend.csv', encoding='utf-8-sig', newline='') as handle:
        listed = {row['ID']: row for row in csv.DictReader(handle)}
    defences, by_iri = {}, {}
    for key, node in nodes.items():
        code = first(node.get('d3f:d3fend-id'))
        if code not in listed:
            continue
        article = clean(node.get('d3f:kb-article'))
        how = re.search(r'(?s)##\s*How it works\s*(.*?)(?=\n##\s|\Z)', article)
        care = re.search(r'(?s)##\s*Considerations\s*(.*?)(?=\n##\s|\Z)', article)
        by_iri[ident(key.replace('d3f:', '#'))] = code
        defences[code] = dict(n=first(node.get('rdfs:label')), t=listed[code]['D3FEND Tactic'], d=clean(node.get('d3f:definition')),
                              s=[str(x) for x in as_list(node.get('d3f:synonym'))], h=(how.group(1) if how else '').strip(), c=(care.group(1) if care else '').strip())
    attacks = {}
    for node in nodes.values():
        code = first(node.get('d3f:attack-id'))
        if re.fullmatch(r'T\d{4}(\.\d{3})?', code) and not node.get('owl:deprecated'):
            attacks[code] = dict(n=first(node.get('rdfs:label')), d=clean(node.get('d3f:definition')), t=[], x=[])
    links = {}
    with open(folder / 'd3fend-full-mappings.csv', encoding='utf-8-sig', newline='') as handle:
        for row in csv.DictReader(handle):
            attack, defence = attacks.get(row['off_tech_id']), by_iri.get(ident(row['def_tech']))
            if attack is None or defence is None:
                continue
            if row['off_tactic_label'] and row['off_tactic_label'] not in attack['t']:
                attack['t'].append(row['off_tactic_label'])
            # a ligação mais direta é a que fala do mesmo objeto dos dois lados; as outras passam por um objeto mais geral
            direct = row['def_artifact_label'] == row['off_artifact_label']
            entry = (0 if direct else 1, '%s %s; %s %s' % (row['def_artifact_rel_label'], row['def_artifact_label'], row['off_artifact_rel_label'], row['off_artifact_label']))
            current = links.setdefault(row['off_tech_id'], {})
            current[defence] = min(current.get(defence, entry), entry)
    for code, found in links.items():
        attacks[code]['x'] = [[d, rank, why] for d, (rank, why) in sorted(found.items(), key=lambda i: (i[1][0], i[0]))]
        attacks[code]['t'].sort()
    weak = {}
    for node in nodes.values():
        code = first(node.get('d3f:cwe-id'))
        if code:
            weak[code] = dict(n=first(node.get('rdfs:label')), d=clean(node.get('d3f:definition')), s=[str(x) for x in as_list(node.get('d3f:synonym'))],
                              p=sorted(ident(p['@id'].replace('d3f:', '#')) for p in as_list(node.get('rdfs:subClassOf')) if str(p.get('@id')).startswith('d3f:CWE-')))
    sources = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in NAMES}
    return dict(versao=version, origem='https://d3fend.mitre.org/ontologies/d3fend/%s/' % version, sha256=sources, defesas=defences, ataques=attacks, fraquezas=weak)


if __name__ == '__main__':
    data = build(sys.argv[1], sys.argv[2])
    target = Path(__file__).resolve().parents[1] / 'ciber' / 'd3fend.json.gz'
    target.parent.mkdir(exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    target.write_bytes(gzip.compress(raw, 9, mtime=0))
    print(target, len(raw), target.stat().st_size, {k: len(data[k]) for k in ('defesas', 'ataques', 'fraquezas')}, 'com defesas:', sum(bool(a['x']) for a in data['ataques'].values()))
