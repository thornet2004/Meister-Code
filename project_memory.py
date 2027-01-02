"""Memória do projeto (0.7.102): a pasta ``memory/`` na raiz do projeto aberto.

Duas coisas, com donos diferentes:

- ``memory/diario.md`` — escrito pela APP no fim de cada pedido em que o agente fez alguma coisa: o que foi pedido, o que
  mudou, o que a prova disse. Não depende de o modelo se lembrar de apontar, e não gasta rondas.
- ``memory/<nota>.md`` + ``memory/MEMORY.md`` — factos duradouros, um por ficheiro, escritos pelo modelo com ``nota_guardar``;
  o índice é a app que o mantém. O índice segue em cada pedido; as notas só se leem quando a tarefa as pede.

O ``progresso.md`` continua a ser o estado de agora. Nada disto guarda chaves: o que parecer segredo é recusado ou tapado.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from pathlib import Path

from coding_tools import atomic
from conversation_import import REDACTED, redact

TOOL = 'nota_guardar'
FOLDER = 'memory'
INDEX = 'MEMORY.md'
DIARY = 'diario.md'
INDEX_LIMIT = 3000        # caracteres do índice que seguem em cada pedido
NOTE_LIMIT = 6000         # uma nota é um facto, não um relatório
MAX_NOTES = 200
MAX_ENTRIES = 200         # entradas guardadas no diário; as mais antigas saem
RECENT = 4                # entradas do diário que seguem em cada pedido
_ENTRY = re.compile(r'(?m)^## ')
_LINE = re.compile(r'^- \[[^\]]*\]\(([^)]+)\)')
DIARY_HEAD = ('# Diário do projeto\n\n> Escrito pela app no fim de cada pedido em que o agente trabalhou (a mais recente primeiro). '
              'Não é para editar à mão nem pelo modelo.\n\n')
INDEX_HEAD = '# Memória do projeto\n\n> Um facto duradouro por ficheiro. O índice é mantido pela app (ferramenta nota_guardar).\n\n'
STATES = dict(completed='concluído', cancelled='interrompido', validation_failed='por validar', needs_resolution='por resolver', error='erro')


def _folder(root) -> Path:
    return Path(root).resolve() / FOLDER


def _read(path: Path, limit: int) -> str:
    try:
        if not path.is_file():
            return ''
        with path.open('rb') as source:
            return source.read(limit * 4 + 1).decode('utf-8-sig', errors='replace')
    except OSError:
        return ''


def slug(name) -> str:
    plain = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', plain).strip('-')[:60]


def _one_line(text, limit) -> str:
    return ' '.join(str(text or '').split())[:limit]


def save(root, name, description, text) -> dict:
    """Guarda (ou substitui) uma nota e a sua linha no índice. ``text`` vazio apaga a nota."""
    key = slug(name)
    if not key or key in ('memory', 'diario'):
        raise ValueError('Indica em «nome» um nome curto para a nota (letras e algarismos).')
    folder = _folder(root)
    path = folder / (key + '.md')
    body = str(text or '').strip()
    summary = _one_line(description, 160)
    if body and not summary:
        raise ValueError('Indica em «descricao» uma frase que diga quando esta nota interessa.')
    if len(body) > NOTE_LIMIT:
        raise ValueError('A nota tem %d caracteres; o máximo são %d. Uma nota guarda um facto: parte-a ou resume-a.' % (len(body), NOTE_LIMIT))
    if redact(body) != body or redact(summary) != summary:
        raise ValueError('A nota parece conter uma chave, um token ou uma palavra-passe. Segredos não se guardam na memória do projeto.')
    rows = [line for line in _read(folder / INDEX, 200000).splitlines() if _LINE.match(line)]
    kept = [line for line in rows if _LINE.match(line).group(1) != key + '.md']
    if not body:
        existed = path.is_file()
        if existed:
            path.unlink()
        if len(kept) != len(rows) or existed:
            atomic(folder / INDEX, (INDEX_HEAD + '\n'.join(kept) + '\n').encode('utf-8'))
        return dict(nota=key, apagada=existed)
    if len(kept) >= MAX_NOTES:
        raise ValueError('A memória do projeto já tem %d notas. Junta ou apaga notas antes de criar outra.' % MAX_NOTES)
    folder.mkdir(parents=True, exist_ok=True)
    new = not path.is_file()
    atomic(path, ('---\nname: %s\ndescription: %s\n---\n\n%s\n' % (key, summary, body)).encode('utf-8'))
    kept.append('- [%s](%s.md) — %s' % (_one_line(name, 80), key, summary))
    atomic(folder / INDEX, (INDEX_HEAD + '\n'.join(kept) + '\n').encode('utf-8'))
    return dict(nota=key, ficheiro='%s/%s.md' % (FOLDER, key), nova=new, notas=len(kept))


def index(root) -> str:
    rows = [line for line in _read(_folder(root) / INDEX, INDEX_LIMIT).splitlines() if _LINE.match(line)]
    text = '\n'.join(rows)
    return text[:INDEX_LIMIT] + ('\n[índice cortado: há notas a mais, junta as parecidas]' if len(text) > INDEX_LIMIT else '')


def _entries(text) -> list:
    starts = [m.start() for m in _ENTRY.finditer(text)]
    return [text[a:b].strip() for a, b in zip(starts, starts[1:] + [len(text)])]


def recent(root, count=RECENT) -> str:
    return '\n\n'.join(_entries(_read(_folder(root) / DIARY, 60000))[:count])


def _relative(root, paths) -> list:
    base = Path(root).resolve()
    out = []
    for item in sorted(str(p) for p in paths or ()):
        try:
            out.append(Path(item).resolve().relative_to(base).as_posix())
        except (ValueError, OSError):
            continue
    return [p for p in out if not p.startswith(FOLDER + '/')]


def entry(root, request, state, steps, changed=(), proof=None, plan=None, answer='', when=None) -> str:
    """O texto de uma entrada do diário. Só factos que a app viu; nada do que o modelo diz de si próprio, fora o início da resposta."""
    when = when or datetime.now()
    tools = [s for s in steps or [] if s.get('kind') not in ('thinking', 'reasoning')]
    failed = sum(1 for s in tools if s.get('ok') is False)
    rows = ['## %s — %s' % (when.strftime('%d/%m/%Y %H:%M'), STATES.get(state, state or 'sem estado')),
            '- Pedido: ' + (redact(_one_line(request, 300)) or '(sem texto)')]
    files = _relative(root, changed)
    if files:
        rows.append('- Ficheiros alterados: ' + ', '.join(files[:12]) + (' e mais %d' % (len(files) - 12) if len(files) > 12 else ''))
    if plan:
        done = sum(1 for t in plan if t.get('state') == 'done')
        left = [t.get('text', '') for t in plan if t.get('state') != 'done']
        rows.append('- Plano: %d de %d tarefas concluídas' % (done, len(plan)) + ('; por fazer: ' + _one_line('; '.join(left), 240) if left else ''))
    rows.append('- Passos: %d' % len(tools) + (' (%d falharam)' % failed if failed else ''))
    results = (proof or {}).get('results') or {}
    if results:
        count = lambda name: sum(1 for r in results.values() if r.get('estado') == name)   # noqa: E731
        parts = ['%d passaram' % count('passou')] + ['%d %s' % (count(k), label) for k, label in (('falhou', 'falharam'), ('saltado', 'não conferidos'), ('pessoa', 'só a pessoa confirma')) if count(k)]
        rows.append('- Conferido pela app: ' + ', '.join(parts))
    elif changed:
        rows.append('- Conferido pela app: não (sem prova declarada ou não corrida)')
    said = redact(_one_line(re.sub(r'\*\*Conferido pela app:\*\*.*', '', str(answer or ''), flags=re.S), 240))
    if said:
        rows.append('- Resposta: ' + said)
    return '\n'.join(rows)


def log(root, request, state, steps, changed=(), proof=None, plan=None, answer='', when=None) -> bool:
    """Acrescenta a entrada ao cimo do diário. Nunca rebenta o pedido: uma falha de disco devolve False."""
    try:
        folder = _folder(root)
        folder.mkdir(parents=True, exist_ok=True)
        old = _entries(_read(folder / DIARY, 400000))
        new = entry(root, request, state, steps, changed, proof, plan, answer, when)
        atomic(folder / DIARY, (DIARY_HEAD + '\n\n'.join([new] + old[:MAX_ENTRIES - 1]) + '\n').encode('utf-8'))
        return True
    except (OSError, ValueError):
        return False


def block(root) -> str:
    """O que segue para o modelo em cada pedido: o índice das notas e as últimas entradas do diário."""
    parts = []
    notes = index(root)
    if notes:
        parts.append('memory/MEMORY.md (índice das notas do projeto; lê a nota com ler_ficheiro quando a tarefa a pedir):\n' + notes)
    last = recent(root)
    if last:
        parts.append('memory/diario.md (últimos pedidos, escrito pela app; o ficheiro tem os anteriores):\n' + last)
    return '\n\n'.join(parts)


__all__ = ['TOOL', 'FOLDER', 'REDACTED', 'save', 'index', 'recent', 'entry', 'log', 'block', 'slug']
