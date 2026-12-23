"""Operações Git estruturadas, sem interpolação de comandos shell."""
from pathlib import Path
import os
import re
import subprocess

NETWORK_TIMEOUT=180  # fetch, pull e push falam com um servidor: mais tempo do que as operações locais
REMOTE_OPERATIONS=('fetch','pull','push')

def run(root,*args,timeout=40):
    # GIT_TERMINAL_PROMPT=0: sem consola, um pedido de utilizador/palavra-passe ficaria pendurado; assim falha logo com a mensagem do Git
    try:result=subprocess.run(['git','-C',str(root),*args],capture_output=True,encoding='utf-8',errors='replace',timeout=timeout,env={**os.environ,'GIT_TERMINAL_PROMPT':'0'},creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired:raise ValueError('O Git não respondeu em %d segundos (servidor inacessível ou à espera de credenciais).'%timeout) from None
    if result.returncode:raise ValueError(clean(result.stderr.strip() or result.stdout.strip() or 'Operação Git falhou.'))
    return result.stdout[:200000]
def clean(text):
    """Tira utilizador e palavra-passe/token de endereços (https://nome:token@servidor/…) antes de mostrar o que quer que seja."""
    return re.sub(r'([a-zA-Z][a-zA-Z0-9+.-]*://)[^/@\s]+@',r'\1',str(text))
def remotes(root):
    """Remotos configurados: [dict(name, url)], com o endereço sem credenciais."""
    found=[]
    for name in run(root,'remote').split():
        try:url=run(root,'remote','get-url',name).strip()
        except ValueError:url=''
        found.append(dict(name=name,url=clean(url)))
    return found
def tracking(root):
    """O que o ramo actual segue e a distância, pelo que este PC já sabe (não fala com o servidor): dict(upstream, ahead, behind)."""
    try:upstream=run(root,'rev-parse','--abbrev-ref','--symbolic-full-name','@{u}').strip()
    except ValueError:return dict(upstream='',ahead=0,behind=0)
    try:behind,ahead=(int(n) for n in run(root,'rev-list','--left-right','--count','@{u}...HEAD').split())
    except ValueError:behind=ahead=0
    return dict(upstream=upstream,ahead=ahead,behind=behind)
def remote_plan(workspace,operation,options):
    """Confere um fetch/pull/push ANTES de o correr e diz o que vai acontecer. Devolve dict(root, remote, url, branch, summary, detail)."""
    root=root_for(workspace);known={item['name']:item['url'] for item in remotes(root)}
    if not known:raise ValueError('Este repositório não tem nenhum remoto configurado.')
    name=str(options.get('remote') or '').strip() or (tracking(root)['upstream'].split('/')[0] if tracking(root)['upstream'] else ('origin' if 'origin' in known else next(iter(known))))
    if name not in known:raise ValueError('Remoto desconhecido: %s. Há: %s.'%(name,', '.join(known)))
    branch=run(root,'branch','--show-current').strip()
    if operation!='fetch' and not branch:raise ValueError('Não há um ramo activo (HEAD solto): troca para um ramo antes.')
    plan=dict(root=root,remote=name,url=known[name],branch=branch,summary='',detail='')
    if operation=='push':
        try:commits=run(root,'log','--format=%h %s','-30','refs/remotes/%s/%s..HEAD'%(name,branch)).splitlines();first=False
        except ValueError:commits=run(root,'log','--format=%h %s','-30').splitlines();first=True
        plan['summary']='Enviar o ramo «%s» para «%s»'%(branch,name)
        plan['detail']='Destino: %s\nRamo: %s%s\n\n%s'%(known[name] or name,branch,' (ainda não existe lá, pelo que este PC sabe)' if first else '',
            ('Commits a enviar (%s):\n'%('os últimos 30' if len(commits)==30 else len(commits))+'\n'.join(commits)) if commits else 'Pelo que este PC sabe, não há commits novos para enviar.')
    return plan
def remote_action(plan,operation):
    """Corre o fetch/pull/push já conferido por remote_plan. Nunca força: um push rejeitado fica rejeitado; o pull só avança em linha recta."""
    root,name,branch=plan['root'],plan['remote'],plan['branch']
    if operation=='fetch':args=('fetch','--prune',name)
    elif operation=='pull':args=('pull','--ff-only',name,branch)
    elif operation=='push':args=('push','--set-upstream',name,branch) if not tracking(root)['upstream'] else ('push',name,branch)
    else:raise ValueError('Operação Git desconhecida.')
    try:text=_network(root,*args)
    except ValueError as exc:
        message=str(exc)
        if operation=='pull' and ('fast-forward' in message or 'diverg' in message.lower()):message+='\n\nO teu ramo e o do servidor seguiram caminhos diferentes. A app só puxa em linha recta, para nunca criar conflitos sozinha: resolve com um merge ou rebase no terminal.'
        if operation=='push' and ('rejected' in message or 'non-fast-forward' in message):message+='\n\nO servidor tem commits que este PC não tem. Puxa primeiro; a app nunca força um envio.'
        raise ValueError(message) from None
    return dict(text=text or {'fetch':'Remoto consultado.','pull':'Já estava actualizado.','push':'Enviado.'}[operation])
def _network(root,*args):
    """Como run, mas com o prazo de rede e a devolver também o que o Git escreve no stderr (é lá que o push e o fetch dizem o que fizeram)."""
    try:result=subprocess.run(['git','-C',str(root),*args],capture_output=True,encoding='utf-8',errors='replace',timeout=NETWORK_TIMEOUT,env={**os.environ,'GIT_TERMINAL_PROMPT':'0'},creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired:raise ValueError('O Git não respondeu em %d segundos (servidor inacessível ou à espera de credenciais).'%NETWORK_TIMEOUT) from None
    text=clean('\n'.join(part.strip() for part in (result.stdout,result.stderr) if part.strip()))[:20000]
    if result.returncode:raise ValueError(text or 'Operação Git falhou.')
    return text
def root_for(workspace):return Path(run(workspace,'rev-parse','--show-toplevel').strip()).resolve()
def status(workspace):
    root=root_for(workspace);raw=run(root,'status','--porcelain=v1','-z','--untracked-files=normal');tokens=iter(raw.split('\0'));changes=[]
    for row in tokens:
        if not row:continue
        code=row[:2];name=row[3:];old=next(tokens,'') if 'R' in code or 'C' in code else None
        changes.append(dict(path=name,status=code,original_path=old,conflict=code in ('DD','AU','UD','UA','DU','AA','UU')))
    try:history=run(root,'log','-12','--format=%h %s')
    except ValueError:history='Sem commits.'
    return dict(root=str(root),branch=run(root,'branch','--show-current').strip(),remotes=remotes(root),**tracking(root),changes=changes,branches=run(root,'for-each-ref','--format=%(refname:short)','refs/heads').splitlines(),history=history,worktrees=run(root,'worktree','list','--porcelain'))
def selected_paths(root,paths):
    if not isinstance(paths,list) or not paths or len(paths)>100:raise ValueError('Seleciona entre 1 e 100 ficheiros.')
    result=[]
    for name in paths:
        if not isinstance(name,str) or not name or name.startswith('-'):raise ValueError('Caminho inválido.')
        p=(root/name).resolve()
        if not p.is_relative_to(root):raise ValueError('Caminho fora do repositório.')
        result.append(p.relative_to(root).as_posix())
    return result
def action(workspace,operation,options):
    root=root_for(workspace)
    if operation=='diff':
        paths=selected_paths(root,options['paths']) if options.get('paths') else []
        return dict(text=run(root,'diff','--no-ext-diff',*(['--cached'] if options.get('staged') else []),'--',*paths))
    if operation in ('stage','unstage'):
        paths=selected_paths(root,options.get('paths'))
        text=run(root,'add','--',*paths) if operation=='stage' else run(root,'restore','--staged','--',*paths)
    elif operation=='commit':
        message=options.get('message','').strip()
        if not message or len(message)>10000:raise ValueError('Escreve uma mensagem de commit até 10000 caracteres.')
        text=run(root,'commit','-m',message)
    elif operation in ('branch','switch','worktree'):
        branch=options.get('branch','').strip()
        if not branch or branch.startswith('-'):raise ValueError('Branch inválida.')
        run(root,'check-ref-format','--branch',branch)
        if operation=='branch':text=run(root,'branch',branch)
        elif operation=='switch':
            if run(root,'status','--porcelain'):raise ValueError('Guarda as alterações num commit antes de trocar de branch.')
            text=run(root,'switch',branch)
        else:
            destination=Path(options.get('path','')).expanduser()
            if not destination.is_absolute():raise ValueError('Indica um caminho absoluto para a worktree.')
            destination=destination.resolve()
            if destination.exists():raise ValueError('Escolhe uma pasta nova para a worktree.')
            text=run(root,'worktree','add',str(destination),branch)
    else:raise ValueError('Operação Git desconhecida.')
    return dict(text=text)
