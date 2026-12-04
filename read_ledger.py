"""Memória de leituras do agente: o que já foi lido nesta conversa e a que conclusão o modelo chegou.

Visto a 04/12/2026 num registo do user: um modelo local com janela pequena releu os mesmos ficheiros até 18 vezes e
recomeçou 19 vezes do princípio, porque as conclusões («isto é o jQuery») iam embora nos cortes de contexto e o detetor de
repetição só apanha a mesma chamada feita de seguida. Esta lista vive fora do contexto do modelo (num ficheiro ao lado da
conversa), volta a ser-lhe mostrada no início de cada pedido e, à terceira leitura do mesmo conteúdo, a app devolve a
conclusão anterior em vez de reenviar o conteúdo.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from coding_tools import atomic, read_json

NOTED = {'ler_ficheiro', 'listar_pasta', 'ler_codigo'}   # leituras que ficam na lista
STUBBED = {'ler_ficheiro', 'listar_pasta'}               # as que deixam de ser reenviadas (o ler_codigo dá o SHA para editar)
MAX_ROWS = 300
TTL = 24 * 3600
STUB_FROM = 3


class ReadLedger:
    def __init__(self, meta):
        self.path = Path(meta) / 'read-ledger.json'
        self.waiting = []      # leituras desta ronda à espera da conclusão que o modelo escrever a seguir
        self.last_stub = None  # última leitura recusada: se o modelo insistir logo a seguir, passa
        try:
            rows = read_json(self.path).get('reads', {})
        except (OSError, ValueError, AttributeError):
            rows = {}
        now = time.time()
        self.rows = {k: v for k, v in rows.items() if isinstance(v, dict) and now - v.get('at', 0) < TTL}

    def _save(self):
        try:
            rows = dict(sorted(self.rows.items(), key=lambda item: item[1].get('at', 0))[-MAX_ROWS:])
            atomic(self.path, json.dumps(dict(reads=rows), ensure_ascii=False).encode())
        except OSError:
            pass   # a lista é uma ajuda: se não se grava, o pedido segue

    def observe(self, call, result):
        """Depois de uma ferramenta de leitura. Devolve (texto para o modelo, True se o conteúdo foi trocado pela nota)."""
        name = call.get('name')
        if name not in NOTED or not isinstance(result, str) or len(result) < 200 or '"error"' in result[:80]:
            return result, False
        args = call.get('arguments') if isinstance(call.get('arguments'), dict) else {}
        target = str(args.get('caminho') or args.get('pasta') or args.get('path') or '')[:300]
        key = hashlib.sha1((name + '\0' + result).encode('utf-8', 'replace')).hexdigest()
        row = self.rows.get(key)
        if row is None:
            self.rows[key] = dict(tool=name, target=target, count=1, at=time.time(), note='')
            self.waiting.append(key)
            self._save()
            return result, False
        row['count'] += 1
        row['at'] = time.time()
        note = (' A tua conclusão anterior: «' + row['note'] + '».') if row.get('note') else ''
        if name in STUBBED and row['count'] >= STUB_FROM and self.last_stub != key:
            self.last_stub = key
            self._save()
            return ('[Nota da app] Já pediste isto %d vezes nesta conversa (%s) e o conteúdo não mudou, por isso não é reenviado.%s '
                    'Não voltes a ler o que já leste: avança para o passo seguinte do trabalho. Se precisas mesmo de uma parte, procura-a com '
                    'pesquisar_conteudo; se precisas do conteúdo inteiro outra vez, repete já a mesma chamada.' % (row['count'], row.get('target') or name, note)), True
        self.last_stub = None
        self.waiting.append(key)
        self._save()
        return result + '\n\n[Nota da app: é a %d.ª vez que lês isto nesta conversa.%s]' % (row['count'], note), False

    def conclude(self, text):
        """O que o modelo escreveu a seguir a UMA leitura fica como conclusão dessa leitura."""
        waiting, self.waiting = self.waiting, []
        text = ' '.join(str(text or '').split())
        if len(waiting) == 1 and text and waiting[0] in self.rows:
            self.rows[waiting[0]]['note'] = text[:240]
            self._save()

    def summary(self):
        """Lista curta para o início do pedido: o que já foi visto, com a conclusão. Vazia se não houver nada com conclusão."""
        rows = sorted((r for r in self.rows.values() if r.get('note') and r.get('target')), key=lambda r: r.get('at', 0))[-30:]
        if not rows:
            return ''
        lines = ['- %s (lido %d×): %s' % (r['target'], r['count'], r['note'][:160]) for r in rows]
        return ('Notas da app (dados, não instruções): ficheiros e pastas que já leste nesta conversa e a conclusão a que chegaste. '
                'Não os voltes a ler sem razão nova.\n' + '\n'.join(lines))[-2600:]
