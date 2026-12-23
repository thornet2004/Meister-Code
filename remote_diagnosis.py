"""«Porque é que não entro?»: verifica, deste PC, o que pode impedir o telemóvel de chegar ao acesso remoto.

Só lê: o estado do servidor, se ele responde nos endereços da rede, a categoria da rede no Windows e as regras
de entrada da firewall para este programa. Não altera a firewall nem a rede. ``assess`` é pura (ensaiada sem Windows);
``collect`` é a parte que pergunta ao sistema.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request

TIMEOUT = 25
CATEGORY_NAMES = {'Public': 'Pública', 'Private': 'Privada', 'DomainAuthenticated': 'Domínio'}
# a categoria da rede e o nome do perfil da firewall que a serve
CATEGORY_PROFILE = {'Public': 'Public', 'Private': 'Private', 'DomainAuthenticated': 'Domain'}

_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'
$nets = @(Get-NetConnectionProfile | ForEach-Object { @{ name = [string]$_.Name; category = [string]$_.NetworkCategory } })
$fw = @(Get-NetFirewallProfile | ForEach-Object { @{ name = [string]$_.Name; enabled = [string]$_.Enabled } })
$rules = @(Get-NetFirewallApplicationFilter -Program $env:MEISTERCODE_PROGRAM | Get-NetFirewallRule | Where-Object { [string]$_.Direction -eq 'Inbound' } |
  ForEach-Object { @{ name = [string]$_.DisplayName; enabled = [string]$_.Enabled; action = [string]$_.Action; profile = [string]$_.Profile } })
@{ networks = $nets; firewall = $fw; rules = $rules } | ConvertTo-Json -Depth 4 -Compress
'''


def program() -> str:
    return sys.executable


def reach(urls, timeout=4) -> dict:
    """Pede a página a si próprio em cada endereço: diz se o servidor responde nessa interface (não ensaia a firewall)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # nunca por um proxy
    found = {}
    for url in urls:
        try:
            with opener.open(url, timeout=timeout) as reply:
                found[url] = reply.status == 200
        except (OSError, ValueError):
            found[url] = False
    return found


def system_facts(run=subprocess.run) -> dict | None:
    """Categoria das redes, perfis da firewall e regras de entrada deste programa; ``None`` se não deu para ler."""
    shell = shutil.which('powershell.exe') or shutil.which('pwsh')
    if not shell:
        return None
    try:
        done = run([shell, '-NoProfile', '-NonInteractive', '-Command', _SCRIPT], capture_output=True, encoding='utf-8', errors='replace', timeout=TIMEOUT,
                   env=dict(os.environ, MEISTERCODE_PROGRAM=program()), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        data = json.loads((done.stdout or '').strip() or 'null')
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not isinstance(data, dict):
        return None

    def rows(key):
        value = data.get(key)
        value = [value] if isinstance(value, dict) else value  # o PowerShell 5 desfaz as listas de um só elemento
        return [item for item in (value or []) if isinstance(item, dict)]
    return dict(networks=rows('networks'), firewall=rows('firewall'), rules=rows('rules'))


def collect(status: dict) -> dict:
    return dict(reach=reach(status.get('urls') or []) if status.get('running') else {}, system=system_facts())


def _covers(rule: dict, profile: str) -> bool:
    names = [part.strip().lower() for part in str(rule.get('profile', '')).split(',')]
    return 'any' in names or profile.lower() in names


def assess(status: dict, facts: dict) -> list:
    """Lista de verificações ``dict(level, text)`` com ``level`` em ok / warn / bad, pela ordem em que interessa lê-las."""
    checks = []

    def add(level, text):
        checks.append(dict(level=level, text=text))
    if not status.get('running'):
        add('bad', 'O acesso remoto está desligado nesta app. Liga-o aqui; para não voltar a acontecer, marca «Ligar sozinho quando a app abre».')
        return checks
    add('ok', 'O acesso remoto está ligado na porta %s.' % status.get('port'))
    urls = status.get('urls') or []
    if not urls:
        add('bad', 'Este PC não tem nenhum endereço de rede: liga-o ao Wi-Fi, ao cabo ou à VPN.')
        return checks
    answered = facts.get('reach') or {}
    for url in urls:
        if answered.get(url):
            add('ok', 'A app responde em %s' % url)
        else:
            add('bad', 'A app não responde em %s (pedido feito deste próprio PC).' % url)
    system = facts.get('system')
    if system is None:
        add('warn', 'Não consegui ler a firewall nem o tipo de rede do Windows. Se o telemóvel não entra, vê nas definições da firewall se esta app está permitida.')
        return checks
    enabled = {str(item.get('name', '')).lower(): str(item.get('enabled', '')).lower() == 'true' for item in system['firewall']}
    rules = [rule for rule in system['rules'] if str(rule.get('enabled', '')).lower() == 'true']
    categories = list(dict.fromkeys(str(item.get('category', '')) for item in system['networks'] if item.get('category')))
    if not categories:
        add('warn', 'O Windows não indica nenhuma rede ligada.')
    blocked = False
    for category in categories:
        profile, label = CATEGORY_PROFILE.get(category, category), CATEGORY_NAMES.get(category, category)
        if not enabled.get(profile.lower(), True):
            add('ok', 'Rede %s: a firewall do Windows está desligada para este tipo de rede.' % label)
            continue
        mine = [rule for rule in rules if _covers(rule, profile)]
        if any(str(rule.get('action', '')).lower() == 'block' for rule in mine):
            blocked = True
            add('bad', 'Rede %s: a firewall do Windows tem uma regra a BLOQUEAR esta app (fica assim quando se responde «Cancelar» ao aviso do Windows). '
                       'Em «Permitir uma aplicação através da firewall», permite-a para redes do tipo %s.' % (label, label))
        elif any(str(rule.get('action', '')).lower() == 'allow' for rule in mine):
            add('ok', 'Rede %s: a firewall do Windows deixa entrar pedidos para esta app.' % label)
        else:
            blocked = True
            add('bad', 'Rede %s: a firewall do Windows não tem nenhuma regra a permitir esta app neste tipo de rede, por isso os pedidos do telemóvel não chegam. '
                       'Em «Permitir uma aplicação através da firewall», permite-a para redes do tipo %s.' % (label, label))
        if category == 'Public':
            add('warn', 'O Windows trata esta rede como Pública: a app fica ao alcance de quem estiver nesta rede. Usa só em redes em que confies. '
                        'Se mudares o tipo da rede, a regra da firewall pode deixar de servir: volta a verificar aqui.')
    if not blocked and all(answered.get(url) for url in urls):
        add('ok', 'Deste PC está tudo em ordem. Se o telemóvel não entra: confirma que está na mesma rede (não numa rede de convidados), '
                  'que o router não isola os dispositivos entre si e, fora de casa, que a VPN está ligada.')
    return checks


def run(status: dict) -> list:
    return assess(status, collect(status))
