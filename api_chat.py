"""Ponte ``Api``: chat — pedido do utilizador, ciclo modelo/ferramentas com streaming, retoma, regenerar/editar/ramificar e despacho de ferramentas.

Classe-base de ``api.Api`` (extraída de ``api.py`` sem alterações ao código).
Os métodos sem ``_`` inicial são chamados pela interface através da ponte do
pywebview. Usa atributos criados em ``Api.__init__`` e outros métodos da
instância através de ``self``.
"""

from __future__ import annotations

import base64
import itertools
import config
import rig
import json
import re
import os
import project_hooks
import project_validation
import providers
import storage
import sys
import threading
import time
import uuid
from agent_runtime import BUILD_CHILD_TOOLS, CHILD_TOOLS, READ_TOOLS
from api_helpers import _resolve_in_scope, _err, _error_turn, _fmt_exc, _now, _ok, _resolve_agent_model, _resolve_model
from chat_messages import _accepts_images, _build_model_messages, _compact_command, _context_tokens, _data_url, _fit_context, MIDDLE_NOTE, TRIM_NOTE, PIN_LEAD, _pinned_request, _has_images, _load_conversation, _memory_system, perf_summary, _read_image_with_vision, _save_attachments, _save_conversation, _vision_model, _without_images
from code_context import CodeIndex, Continuity
from coding_tools import Checkpoints, digest as file_digest
from command_jobs import listing as list_commands, load as load_command
from execution_limits import ExecutionLimits
import execution_limits
import usage_cost
from knowledge_store import KnowledgeStore
from local_tools import GraphMemory, git_query, scoped_path, sqlite_run
from pathlib import Path
from read_ledger import ReadLedger
from task_recovery import Journal, RESUMABLE, listing as list_turn_recovery, location as recovery_location
from tool_catalog import AGENT_TOOLS, BRIEF_WINDOW, BROWSER_TOOLS, CODE_HANDOFF, CODING_TOOLS, LOCAL_TOOLS, RIG_TOOLS, SLIM_WINDOW, _AGENT_TOOL_NAMES, code_handoff_tool, search_when_stuck, slim_tools
from workspace_snapshot import WorkspaceSnapshot
import help_model
import unbacked_claims
import failure_log
import work_proof
import project_memory
from api_agent import project_memory_on
import knowledge
import work_reports
import browser_view

INTERJECTION = ("[Mensagem do utilizador, escrita enquanto trabalhavas. Lê-a e tem-na em conta JÁ: se muda o que te foi pedido, muda de rumo; "
                "se é uma informação ou correção, usa-a; se é uma pergunta, responde e continua o trabalho.]\n%s")
PLAN_GATE = ('Ação recusada pela app: este pedido já alterou um ficheiro e ia alterar outro sem plano. Chama primeiro tarefas_definir com a lista inteira — '
             'o que já fizeste (concluida), o que estás a fazer (em_curso), o que falta (pendente) e como vais verificar — e depois repete esta alteração. Nada foi escrito.')
GATE_TRIES = 2   # recusas por pedido; à terceira a app deixa passar e di-lo nos passos, para o pedido não encravar
UNPROVED = '[Não conferido: o modelo alterou ficheiros e não declarou como se confere o trabalho; a app não correu nenhuma prova.]'
WRITE_TOOLS = ('escrever_ficheiro', 'aplicar_patch', 'binario_alterar')   # contam para o aviso de planear; cortar/juntar sprites não
# Ver antes de dar por feito (0.7.44): se o pedido mexeu em algo que se vê (página, jogo, janela) e o modelo ia acabar sem ter
# olhado para o resultado depois da última alteração, é mandado correr e olhar. Uma vez por pedido.
LOOK_TOOLS = ('ver_janela', 'browser_ver')
LOOK_FIRST = ('Antes de dares o trabalho por feito: neste pedido alteraste %s, que tem parte visual, e ainda não viste o resultado a correr depois da última alteração. '
              'Corre-o e olha: para um programa com janela, processo_iniciar e depois ver_janela; para uma página, browser_abrir e depois browser_ver. Usa a «pergunta» para '
              'conferires o que o pedido exigia (está lá? no sítio certo? com o tamanho certo?). Se o que vires não bater com o pedido, corrige e volta a olhar. '
              'Se não der para correr aqui ou se afinal isto não tem parte visual, diz isso numa frase em vez de afirmares que funciona.')
_VISUAL_SUFFIXES = ('.html', '.htm', '.css', '.vue', '.svelte', '.lua', '.gd', '.tscn', '.qml', '.xaml')
_WEB_SCRIPTS = ('.js', '.jsx', '.ts', '.tsx', '.mjs')
_VISUAL_IMPORT = re.compile(r'\b(?:import|from)\s+(pygame|tkinter|customtkinter|PyQt\d|PySide\d|arcade|pyglet|kivy|turtle|ursina|panda3d|wx|dearpygui)\b')


def _visual_file(path) -> bool:
    """O ficheiro alterado tem parte visual? Páginas e cenas; scripts web com um HTML ao lado ou na raiz; Python que abre janela."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in _VISUAL_SUFFIXES:
        return True
    try:
        if suffix in _WEB_SCRIPTS:
            return any(path.parent.glob('*.htm*')) or any(path.parent.parent.glob('*.htm*'))
        if suffix == '.py':
            return bool(_VISUAL_IMPORT.search(path.read_text(encoding='utf-8', errors='ignore')[:200000]))
    except OSError:
        pass
    return False
FINAL_REVIEW = ('Antes de dares o trabalho por terminado, faz uma revisão final. Relê os ficheiros que alteraste neste pedido (com ler_codigo ou ler_ficheiro) e '
                'procura descuidos: código por acabar ou comentários «TODO», nomes que não existem, ficheiros ou imagens referidos mas em falta, erros de sintaxe, '
                'e partes do pedido que ficaram por fazer. Se tiveres a ferramenta lsp_diagnosticos, corre-a nos ficheiros de código que alteraste para apanhar erros de '
                'sintaxe e de tipo de forma automática (não confies só na leitura à vista), sobretudo se este projeto não tiver testes a correr. '
                'Se alteraste uma página ou jogo que está aberto no browser, vê também a consola (browser_consola). '
                'Corrige o que encontrares. Se estiver tudo certo, responde só com uma frase a dizer que reviste e o que conferiste; não repitas o resumo anterior.')

# Quantas vezes um pedido se retoma sozinho quando a resposta é cortada por tamanho, antes de parar e pedir «Continuar».
MAX_AUTO_CONTINUE=8
# Textos afinados pelos do OpenCode (03/12/2026): «parte em pedaços mais pequenos» evita bater outra vez no mesmo limite.
CONTINUE_AFTER_LENGTH=('A tua resposta anterior foi cortada por atingir o limite de tamanho (stop reason: length). Não peças desculpa, não resumas '
                       'o que já fizeste e não te repitas. Continua exatamente de onde ficaste, sem recomeçar o trabalho, e parte o que falta em '
                       'pedaços mais pequenos (ficheiros e respostas mais curtos, um passo de cada vez); se já tens a informação de que precisas, conclui.')
# Fim «com classe»: ao bater num limite do pedido, o modelo ainda escreve um ponto de situação em vez de o pedido acabar a seco.
LIMIT_SUMMARY_PROMPT=('LIMITE DO PEDIDO ATINGIDO: %s As ferramentas ficam desligadas até à próxima mensagem do utilizador. '
                      'Responde só com texto, sem chamar nenhuma ferramenta, e de forma curta: (1) diz que o limite deste pedido foi atingido; '
                      '(2) resume o que já ficou feito; (3) lista o que ficou por fazer; (4) recomenda o próximo passo. '
                      'Não peças desculpa nem repitas o que já escreveste.')


class ChatApi:
    # ------------------------------------------------------------------ #
    # CHAT (texto + média + agente) — no contexto do projeto ativo
    # ------------------------------------------------------------------ #
    def chat(self, user_text: str, attachments: list = None) -> dict:
        # os telemóveis ligados pelo acesso remoto acompanham também as mensagens escritas na janela
        self._remote('turn_started')
        self._interjections.clear()
        self._chat_active = True
        try:
            result = self._chat_request(user_text, attachments)
        finally:
            self._chat_active = False
            self._remote('turn_finished')
        # mensagens escritas a meio que já não chegaram ao modelo (pedido parado, ou escritas no último instante): voltam à caixa
        unread = self._take_interjections()
        if unread and isinstance(result, dict):
            result['unread'] = unread
        return result

    def _take_interjections(self) -> list:
        taken = []
        while self._interjections:
            try:
                taken.append(self._interjections.popleft())
            except IndexError:
                break
        return taken

    def _chat_request(self, user_text: str, attachments: list = None) -> dict:
        try:
            cfg = config.load_config()
            if self._ensure_context(cfg):
                config.save_config(cfg)
            meta_dir, output_dir = config.resolve_context(cfg)
            user_text = (user_text or "").strip()
            attachments = attachments or []
            if not user_text and not attachments:
                return _err("Escreve uma mensagem ou anexa um ficheiro.")

            compact_instruction = _compact_command(user_text)
            if compact_instruction is not None:
                if attachments:
                    return _err("O comando /compact não usa anexos.")
                return self.compact_context(compact_instruction)

            conv = _load_conversation(meta_dir)
            if self._auto_compact(meta_dir, cfg):
                conv = _load_conversation(meta_dir)
            saved = _save_attachments(attachments, meta_dir)
            user_msg = {
                "role": "user",
                "text": user_text,
                "media": [{"path": s["path"], "type": s["media"]} for s in saved if s["media"] != "file"],
                "files": [
                    {"name": s["name"], "path": s["path"], "kind": s["kind"], "mime": s["mime"]}
                    for s in saved
                ],
                "created_at": _now(),
            }
            conv.append(user_msg)
            return self._run_chat_turn(cfg, conv, meta_dir, output_dir, user_text)
        except providers.ProviderError as exc:
            # Mantém a mensagem do utilizador e regista o erro como resposta.
            try:
                conv.append(_error_turn(str(exc)))
                _save_conversation(conv, meta_dir)
                self._touch_conversation(cfg, user_text)
            except Exception:  # noqa: BLE001
                pass
            return _err(str(exc))
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def _remote(self, method, *args):
        """Avisa os telemóveis ligados pelo acesso remoto, se estiver ligado. Nunca pode partir a conversa."""
        remote = getattr(self, '_remote_control', None)
        if remote is not None and remote.running():
            try:
                getattr(remote, method)(*args)
            except Exception:  # noqa: BLE001
                pass

    def _stream_js(self, script):
        if self._window is None:
            return
        try:
            self._window.evaluate_js(script)
        except Exception:  # noqa: BLE001
            pass

    def _push_tasks(self, tasks):
        """Mostra a lista de tarefas na interface sem esperar pelo fim da resposta."""
        self._stream_js("window.showAgentTasks && window.showAgentTasks(" + json.dumps(tasks) + ")")

    def _tasks_tool(self, args, meta_dir, steps):
        """Ferramenta ``tarefas_definir``: substitui a lista inteira e mostra-a em direto."""
        states = {'pendente': 'open', 'em_curso': 'doing', 'concluida': 'done'}
        labels = {value: key for key, value in states.items()}
        try:
            raw = args.get('tarefas')
            if not isinstance(raw, list):
                raise ValueError('Indica a lista em "tarefas".')
            items = []
            for row in raw:
                if not isinstance(row, dict) or row.get('estado', 'pendente') not in states:
                    raise ValueError('Cada tarefa tem "texto" e "estado" (pendente, em_curso ou concluida).')
                items.append(dict(text=row.get('texto'), state=states[row.get('estado', 'pendente')]))
            tasks = Continuity(meta_dir).set_tasks(items)['tasks']
            self._push_tasks(tasks)
            marks = {'open': '☐', 'doing': '▶', 'done': '☑'}
            steps.append(dict(kind='tasks', title='tarefas_definir', body='\n'.join(marks[t['state']] + ' ' + t['text'] for t in tasks)[:2000] or 'Lista limpa.', ok=True))
            return json.dumps(dict(tarefas=[dict(texto=t['text'], estado=labels[t['state']]) for t in tasks], concluidas=sum(t['state'] == 'done' for t in tasks), total=len(tasks)), ensure_ascii=False)
        except Exception as exc:  # noqa: BLE001
            steps.append(dict(kind='tasks', title='tarefas_definir', body=str(exc), ok=False))
            return json.dumps({'error': str(exc)}, ensure_ascii=False)

    def _plan_gate(self, tc, agent_ctx, tools, meta_dir, steps) -> str:
        """Planear primeiro (0.7.102): sem lista de tarefas, o segundo ficheiro diferente do pedido não é alterado.

        Devolve o texto da recusa, ou '' para deixar passar. Um só ficheiro passa sempre (uma correção de uma linha não precisa de
        plano); o cérebro (progresso.md, memory/) não conta; uma lista por acabar de um pedido anterior conta como plano."""
        if tc.get('name') not in WRITE_TOOLS or agent_ctx.get('_planned') or not agent_ctx.get('plan_first', True):
            return ''
        if agent_ctx.get('subagent') or agent_ctx.get('voice') or not any(t['function']['name'] == 'tarefas_definir' for t in tools or []):
            return ''
        args = tc.get('arguments') or {}
        rows = args.get('alteracoes') if isinstance(args.get('alteracoes'), list) else []
        names = [str(args.get('caminho') or '')] + [str(row.get('caminho') or '') for row in rows if isinstance(row, dict)]
        base = Path(agent_ctx.get('base') or '.')
        targets = set()
        for name in filter(None, names):
            path = Path(name) if Path(name).is_absolute() else base / name
            try:   # o cérebro do projeto não conta: progresso.md e a pasta memory/ da raiz
                inside = Path(os.path.abspath(str(path))).relative_to(os.path.abspath(str(agent_ctx.get('_project') or base))).parts
            except ValueError:
                inside = ()
            if inside and (inside[0].lower() == project_memory.FOLDER or [part.lower() for part in inside] == ['progresso.md']):
                continue
            targets.add(os.path.normcase(os.path.abspath(str(path))))
        seen = agent_ctx.setdefault('_gate_files', set())
        if len(seen | targets) <= 1:
            seen.update(targets)
            return ''
        try:
            if any(t.get('state') in ('open', 'doing') for t in Continuity(meta_dir).load().get('tasks') or []):
                agent_ctx['_planned'] = True
                return ''
        except (OSError, ValueError):
            pass
        if agent_ctx.get('_gate_refusals', 0) >= GATE_TRIES:
            agent_ctx['_planned'] = True
            steps.append(dict(kind='tool', title='plano não escrito', body='A app pediu o plano %d vezes e o modelo não o escreveu; a alteração seguiu sem plano.' % GATE_TRIES, ok=False))
            return ''
        agent_ctx['_gate_refusals'] = agent_ctx.get('_gate_refusals', 0) + 1
        steps.append(dict(kind='tool', title='plano exigido', body='O modelo ia alterar um segundo ficheiro sem lista de tarefas; a app recusou a alteração até ele escrever o plano (%d/%d).' % (agent_ctx['_gate_refusals'], GATE_TRIES), ok=True))
        return PLAN_GATE

    def _write_diary(self, agent_ctx, meta_dir, user_text, turn_state, steps, answer) -> None:
        """Diário do projeto (0.7.102): a app aponta o pedido em memory/diario.md quando o agente mexeu em alguma coisa."""
        if not project_memory_on(agent_ctx):
            return
        acted = (agent_ctx.get('_edited_paths') or agent_ctx.get('_workspace_changed') or agent_ctx.get('_proof')
                 or any(s.get('title') in ('executar_comando', 'processo_iniciar', 'tarefas_definir') for s in steps))
        if not acted:
            return
        plan = None
        if any(s.get('title') == 'tarefas_definir' and s.get('ok') for s in steps):
            try:
                plan = Continuity(meta_dir).load().get('tasks') or None
            except (OSError, ValueError):
                plan = None
        project_memory.log(agent_ctx['_project'], user_text, turn_state, steps, agent_ctx.get('_edited_paths') or (), agent_ctx.get('_proof'), plan, answer)

    def _proof_tool(self, args, agent_ctx, steps):
        """Ferramenta ``prova_definir``: guarda o que a app vai conferir no fim do pedido (work_proof.py)."""
        try:
            points = work_proof.normalize(args.get('pontos'))
            agent_ctx['_proof'] = work_proof.declare(agent_ctx.get('_proof'), points)
            steps.append(dict(kind='tasks', title=work_proof.TOOL, body='\n'.join('☐ %s (%s)' % (p['texto'], p['tipo']) for p in points), ok=True))
            note = '' if any(p['tipo'] != 'pessoa' for p in points) else ' Nenhum ponto é conferível pela app: se algum puder ser provado com um comando ou uma página, acrescenta-o.'
            return json.dumps(dict(pontos=len(points), nota='A app corre estas provas quando acabares.' + note), ensure_ascii=False)
        except ValueError as exc:
            steps.append(dict(kind='tasks', title=work_proof.TOOL, body=str(exc), ok=False))
            return json.dumps({'error': str(exc)}, ensure_ascii=False)

    def _run_proof(self, agent_ctx, meta_dir, steps) -> bool:
        """Corre as provas declaradas, com as mesmas aprovações, cópias de segurança e diário dos comandos do agente."""
        proof, root = agent_ctx['_proof'], agent_ctx.get('_guidance_root') or agent_ctx['base']
        journal = agent_ctx.get('_recovery_journal')
        started = time.monotonic()
        snapshot, key = WorkspaceSnapshot(meta_dir, root, 'Prova do trabalho'), None
        if any(p['tipo'] == 'comando' for p in proof['points']):
            try:
                key = snapshot.begin()
            except Exception:  # noqa: BLE001  (sem cópia de segurança não se corre nada: os comandos ficam por conferir)
                pass

        def run(command, seconds):
            if key is None:
                raise RuntimeError('não foi possível fazer a cópia de segurança do projecto antes de correr o comando')
            if project_hooks.denied(agent_ctx.get('_hook_plan', {}), 'executar_comando') or not self._approve_command(command, 'Conferir o trabalho', command + '\n(em %s)' % root, agent_ctx):
                return dict(state='denied')
            job = self._commands.start(meta_dir, work_proof.shell(command) if os.name == 'nt' else command, root, seconds)
            while True:
                result = load_command(meta_dir, job['id'])
                if result['state'] not in ('starting', 'running', 'cancelling'):
                    return dict(result, output=result.get('output') or result.get('message') or '')
                if self._cancel_chat.wait(.1):
                    self._commands.cancel(meta_dir, job['id'])

        def resolve(path):
            target, problem = _resolve_in_scope(path, dict(agent_ctx, base=str(root)))
            if problem:
                raise ValueError(problem)
            return target
        action = journal.begin(dict(name='prova_correr', arguments=dict(pontos=len(proof['points']), vez=proof['rounds'] + 1)), True) if journal else None
        try:
            try:
                good = work_proof.verify(proof, run, resolve, self._cancel_chat)
            finally:   # uma prova nunca fica com os dados da pessoa: visto a 27/12/2026, o modelo gravou por cima de um .csv para se testar
                if key:
                    snapshot.finish(key)
                    restored = snapshot.undo(key)
                    proof['restored'] = sorted(set(proof.get('restored') or []) | set(restored))
        except Exception as exc:
            if action:
                journal.failed(action, str(exc))
            raise
        text = work_proof.report(proof)
        if action:
            journal.returned(action, text)
        proof['seen'] = project_validation.code_fingerprint(root)
        steps.append(dict(kind='validation', title='Prova do trabalho', body=text, ok=good, duration_ms=int((time.monotonic() - started) * 1000)))
        return good

    def _slim_for_model(self, model, tools, conv, agent_ctx):
        """Envio magro para modelos de janela pequena (ver tool_catalog.SLIM_WINDOW): lista das instruções só com nomes e, na
        janela mais pequena, sem os grupos de ferramentas de que o pedido não fala. Marca o agent_ctx para as instruções."""
        try:
            window = int(((model or {}).get('defaults') or {}).get('context_window') or 0)
        except (TypeError, ValueError):
            window = 0
        agent_ctx.pop('_brief_tools', None);agent_ctx.pop('_hidden_tools', None)
        if not 0 < window <= BRIEF_WINDOW:
            return tools
        agent_ctx['_brief_tools'] = True
        if window > SLIM_WINDOW:
            return tools
        recent = conv[-40:]
        text = '\n'.join(str(m.get('text') or '') for m in [m for m in recent if m.get('role') == 'user'][-6:])
        used = {str(step.get('title') or '') for m in recent if m.get('role') == 'assistant' for step in (m.get('steps') or [])}
        tools, hidden = slim_tools(tools, text, used)
        if hidden:agent_ctx['_hidden_tools'] = hidden
        return tools

    @staticmethod
    def _is_rig(cfg, provider):
        return provider.get('id') == (rig.find(cfg) or {}).get('id')

    def _record_failure(self, cfg, agent_ctx, adapter, provider, model, state, why, user_text, steps, answer, shared, before=None):
        """Regista na rig um trabalho que o modelo não acabou e, com `shared`, manda também a ficha. Nunca levanta erro."""
        try:
            if not agent_ctx or not agent_ctx.get('on') or agent_ctx.get('voice'):return
            clean = work_reports.clean
            key = failure_log.add(failure_log.path(), model_id=(model or {}).get('id'), state=state, why=clean(why), task=' '.join(clean(user_text).split()),
                                  summary=work_reports.digest(user_text, steps, answer, state, before), share=bool(shared))
            self._deliver_failures(cfg, agent_ctx)
            if shared:
                work_reports.write(adapter, provider, model, shared, user_text=user_text, steps=steps, answer=answer, state=state, before=before, failure=key)
        except Exception:  # noqa: BLE001  (o registo é um extra: nunca estraga o pedido)
            pass

    @staticmethod
    def _deliver_failures(cfg, agent_ctx):
        try:
            if agent_ctx.get('share_reports', True):
                failure_log.deliver(work_reports.target(cfg))
        except Exception:  # noqa: BLE001
            pass

    def _run_chat_turn(self, cfg, conv, meta_dir, output_dir, user_text, resume_run=None, resume_instruction=''):
        """Corre o modelo sobre a conversa atual; o último item já é a pergunta."""
        agent_ctx=None;journal=None;provider=model=None;steps=[];worked=False;turn_state='error';token=str(Path(meta_dir).resolve())
        with self._turn_lock:
            if token in self._active_contexts:return _err('Já existe um pedido em execução neste contexto.')
            self._active_contexts.add(token)
        try:
            _save_conversation(conv,meta_dir)

            provider, model = _resolve_agent_model(cfg,cfg.get('preferences',{}).get('agent_profile','build'))
            if provider is None or model is None:
                # Nada é escolhido pela app (decisão do user, 24/11/2026): sem modelo de conversa, diz-se onde o escolher.
                msg = (
                    "Não há modelo de conversa escolhido. Escolhe um em «💬 Conversa», por baixo da caixa de mensagem: "
                    "é ele que interpreta os pedidos."
                )
                mine = rig.find(cfg) or {}
                if mine.get('base_url') and not mine.get('enabled'):
                    msg += " Para conversar com a tua rig: Configurações → «Onde correm os modelos» → «Provedor local»."
                conv.append(_error_turn(msg))
                _save_conversation(conv, meta_dir)
                self._touch_conversation(cfg, user_text)
                return _err(msg)

            agent_ctx = self._agent_context(cfg)
            self._live_agent_ctxs.append(agent_ctx)  # para uma mudança de modo a meio do pedido valer logo (api.set_agent_settings)
            if resume_run:
                journal=Journal(recovery_location(meta_dir,resume_run,'turn'),provider.get('api_key',''));journal.reconcile(meta_dir);journal.reopen(provider['id'],model['id'])
            else:
                key=uuid.uuid4().hex;journal=Journal(recovery_location(meta_dir,key,'turn'),provider.get('api_key',''));data=journal.create(key,user_text,agent_ctx['_guidance_root'],provider['id'],model['id'],'turn');data['profile']=agent_ctx['profile']
                original=conv[-1] if conv and conv[-1].get('role')=='user' else {};data['input_media']=original.get('media',[]);data['input_files']=original.get('files',[]);journal.save(data)
            agent_ctx['_recovery_journal']=journal
            agent_ctx['_hook_plan']=project_hooks.status(agent_ctx['_guidance_root'],meta_dir)['plan']
            if resume_run and journal.load().get('code_changed'):agent_ctx['_workspace_changed']=True
            if conv and conv[-1].get('role')=='user':conv[-1]['turn_id']=journal.load()['id'];_save_conversation(conv,meta_dir)
            agent_ctx['_checkpoint_meta']=str(meta_dir)
            agent_ctx['_checkpoint_title']=user_text[:160]
            chat_adapter = providers.get_chat_adapter(provider.get("kind", ""))
            all_tools = self._available_tools(cfg, agent_ctx)
            # Ferramentas locais de que o pedido fala (ou já usadas nesta conversa): as operações vão diretamente na lista.
            agent_ctx.pop('_direct_ops', None)
            if agent_ctx.get('on') and not agent_ctx.get('readonly'):
                try:
                    recent = conv[-40:]
                    said = '\n'.join(str(m.get('text') or '') for m in [m for m in recent if m.get('role') == 'user'][-6:])
                    done = {str(step.get('title') or '') for m in recent if m.get('role') == 'assistant' for step in (m.get('steps') or [])}
                    direct, owners = self._folder_tools.direct(cfg, said, done, {t['function']['name'] for t in all_tools})
                    if direct:
                        all_tools = [*all_tools, *direct];agent_ctx['_direct_ops'] = owners
                except Exception:  # noqa: BLE001  (é um atalho: sem ele fica o caminho por ferramentas_executar)
                    pass
            tools = self._slim_for_model(model, all_tools, conv, agent_ctx)
            # Modelo de «💻 Código»: o da conversa interpreta o pedido e passa-lhe o trabalho de programar, tal como chama os de
            # Sem um escolhido (ou sendo o mesmo), é o da conversa que programa.
            code_provider, code_model = (None, None) if agent_ctx.get('readonly') else _resolve_model(cfg, 'code')
            if code_model is not None and (code_provider['id'], code_model['id']) != (provider['id'], model['id']):
                tools = [*tools, code_handoff_tool(code_model.get('name') or code_model['id'])]
            else:
                code_model = None
            # Modelo de «🆘 Ajuda»: um segundo modelo (normalmente online) a quem o da conversa pode pedir apoio quando se
            # vê bloqueado. Vale também em modo local — o caso do user é o modelo da rig às voltas numa tarefa.
            help_provider, help_model_sel = (None, None) if agent_ctx.get('readonly') else help_model.resolve(cfg, (provider['id'], model['id']))
            help_takeover, help_label, help_limit = False, '', 0
            if help_model_sel is not None:
                help_limit = help_model.limit(cfg)  # escolhido pelo utilizador; 0 = sem limite
                help_label = help_model_sel.get('name') or help_model_sel['id']
                # Dois modos (pedido do user, 09/12/2026: em texto «não está a ser muito útil»): o modelo de ajuda toma conta do
                # pedido com as ferramentas e os ficheiros, ou só dá conselho em texto como na 0.7.28.
                help_takeover = help_model.mode(cfg) == 'takeover'
                tools = [*tools, help_model.takeover_tool(help_label) if help_takeover else help_model.help_tool(help_label, help_limit)]
            help_calls = 0
            claim_nudged = False
            unbacked_nudged = False
            refusal_nudged = False
            help_handoff = help_refused = False
            handoff = False
            # Na conversa por voz, não se injeta o código do projeto no prompt (visto a 24/11/2026: o agente demorava uma
            # eternidade a responder). Esse bloco (~3 mil tokens) ia logo a seguir às instruções e mudava a cada pergunta, o
            # que obrigava a rig a reprocessar todo o histórico em cada turno. Sem ele, o modelo responde depressa e continua
            # a poder ler ficheiros com as ferramentas quando lho pedires.
            voice = bool(agent_ctx.get('voice'))
            self._attach_project_context(agent_ctx,meta_dir,user_text,not voice)
            if voice:agent_ctx.pop('_code_context',None);agent_ctx.pop('_continuity',None)
            # Memória de leituras (read_ledger.py): o que já foi lido nesta conversa e a conclusão, para o modelo não andar em círculo.
            ledger = ReadLedger(meta_dir)
            if not voice:agent_ctx['_seen_files'] = ledger.summary()
            if not voice and agent_ctx.get('on') and agent_ctx.get('learn', True) and not agent_ctx.get('subagent'):
                import lessons
                agent_ctx['_lessons'] = lessons.prompt(user_text)
            shared = work_reports.target(cfg, provider) if not voice and agent_ctx.get('on') and agent_ctx.get('share_reports', True) else None
            # falha_registar (0.7.100): também por voz; só quando é o modelo da rig a responder, como as outras fichas
            agent_ctx['_report_target'] = work_reports.target(cfg, provider) if agent_ctx.get('on') and agent_ctx.get('share_reports', True) else None
            agent_ctx['_model_id'] = (model or {}).get('id')
            reports = work_reports.remembered(shared, user_text) if shared else ''   # o que outros trabalhos na rig já ensinaram (0.7.67)
            if voice and agent_ctx.get('_report_target'):   # 0.7.100: por voz, só o que uma pessoa mandou registar ou corrigiu
                reports = work_reports.remembered(agent_ctx['_report_target'], user_text, only=('pessoa',))
            if reports:agent_ctx['_lessons'] = '\n\n'.join(filter(None, (agent_ctx.get('_lessons'), reports)))
            model_messages = _build_model_messages(conv, agent_ctx, tools)
            # um modelo só de texto recusa o pedido inteiro se a conversa levar imagens (por exemplo as geradas antes)
            vision = _accepts_images(provider, model)
            model_messages.insert(1,dict(role='system',content=self._hooks_description(agent_ctx)))
            if resume_run:model_messages.insert(-1,dict(role='user',content=journal.prompt()+'\nInstrução adicional: '+resume_instruction))
            memory = GraphMemory(meta_dir).search()
            memory_message = _memory_system(memory)
            if memory_message:
                model_messages.insert(1, memory_message)

            generated: list[dict] = []
            steps: list[dict] = []
            if agent_ctx.get('_lessons'):steps.append(dict(kind='tool', title='relatórios da rig lembrados' if reports else 'lições lembradas', body=agent_ctx['_lessons'][:1500], ok=True))
            parts: list[str] = []
            # Modelo de conversa só de texto + imagem no pedido: se o provedor tiver um modelo que vê (ex.: o da rig),
            # ele LÊ a imagem e a conversa continua com o modelo forte a responder sobre a leitura — sem trocar de modelo.
            if not vision:
                reader = _vision_model(provider)
                if reader is not None and reader.get('id') != (model or {}).get('id') and _has_images(model_messages):
                    self._stream_js("window.setStatusMessage && window.setStatusMessage('🖼️ A ler a imagem…')")
                    model_messages, note = _read_image_with_vision(chat_adapter, provider, reader, model_messages)
                    label = reader.get('name') or reader.get('id') or 'visão'
                    if note == 'ok':
                        steps.append(dict(kind='tool', title='leitura da imagem', body='A imagem foi lida pelo modelo de visão (%s); a resposta usa essa leitura.' % label, ok=True))
                    elif note and note.startswith('erro:'):
                        steps.append(dict(kind='tool', title='leitura da imagem', body='Não consegui ler a imagem com o modelo de visão: ' + note[5:], ok=False))
                model_messages = _without_images(model_messages)
            usage_totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
            # Tempos do servidor (llama.cpp/rig), somados ao longo das rondas: dão tok/s de geração, reuso de cache e
            # aceitação do MTP. Só se preenche quando o servidor os manda (ver providers/openrouter._chat_stream).
            timings_totals = {k: 0 for k in ("prompt_n", "predicted_n", "prompt_ms", "predicted_ms", "cache_n", "draft_n", "draft_n_accepted")}
            reported_cost = None  # soma do custo devolvido pelo provedor, quando vem
            cancelled = False
            turn_state='completed';last_reply=''
            validation_report=None;validation_rounds=0;last_validation=None;auto_continues=0;stall_nudges=0;worked=False;rounds=0;was_cut=False;unfinished=0
            pin = '' if voice else _pinned_request(conv)
            buffer = []
            last_flush = [0.0]

            def flush():
                if not buffer:
                    return
                text = "".join(buffer)
                buffer.clear()
                self._stream_js("window.appendStream && window.appendStream(" + json.dumps(text) + ")")
                self._remote('stream_text', text)

            def on_delta(text):
                buffer.append(text)
                now = time.monotonic()
                if len(buffer) >= 20 or now - last_flush[0] >= 0.05:
                    last_flush[0] = now
                    flush()

            self._cancel_chat.clear()
            limits=ExecutionLimits(cfg.get('preferences',{}).get('execution_limits'))
            # Texto em repetição (0.7.43): se a resposta que está a chegar acaba no mesmo bloco escrito muitas vezes, corta-se o envio
            # do modelo em vez de esperar pelo limite de tamanho. Vê-se de 400 em 400 caracteres.
            text_loop = threading.Event()
            text_seen = [0]
            text_loops = 0
            user_cancel = self._cancel_chat

            class _Stopper:
                @staticmethod
                def is_set():
                    return user_cancel.is_set() or text_loop.is_set()

            stopper = _Stopper()

            # Afirmação sem suporte (0.7.92): enquanto neste pedido não houver nenhuma ferramenta com sucesso, o texto segue frase
            # a frase e, à primeira que afirme trabalho feito («Está feito», «Encontrei…»), o resto dessa resposta fica retido.
            # Se a resposta acabar descartada (ver unbacked_claims), nunca chega ao ecrã nem à voz; senão, é entregue inteira.
            # Antes disto a voz já tinha dito a frase falsa quando a trava a descartava.
            gate = dict(held='', kept=[], shut=False)

            def release(deliver=True):
                text = gate['held'] + ''.join(gate['kept'])
                gate.update(held='', kept=[], shut=False)
                if deliver and text:
                    on_delta(text)

            def gated(text):
                watch_refusal = not refusal_nudged and bool(unbacked_claims.web_tool(tools))
                if (unbacked_nudged and not watch_refusal) or not agent_ctx.get('on') or not tools or unbacked_claims.backed(steps):
                    release()
                    on_delta(text)
                    return
                if gate['shut']:
                    gate['kept'].append(text)
                    return
                gate['held'] += text
                while True:
                    sentence = re.match(r'[\s\S]*?(?:[.!?…:;](?=\s)|\n)', gate['held'])
                    if not sentence:
                        break
                    if (not unbacked_nudged and unbacked_claims.claims(sentence.group(0))) or (watch_refusal and unbacked_claims.denies(sentence.group(0))):
                        gate['shut'] = True
                        return
                    gate['held'] = gate['held'][sentence.end():]
                    on_delta(sentence.group(0))

            def watched(text):
                gated(text)
                if len(text) - text_seen[0] >= 400 or len(text) < text_seen[0]:
                    text_seen[0] = len(text)
                    if execution_limits.repeated_tail(text):
                        text_loop.set()
            self._stream_js("window.startStream && window.startStream()")
            self._remote('stream_start')
            try:
                # Sem teto fixo de rondas: param o pedido os limites do utilizador (tempo, tokens, chamadas) e a deteção de repetições.
                # Cada ronda com ferramentas gasta pelo menos uma chamada, por isso este número nunca chega antes do limite de chamadas.
                # Com «chamadas» a 0 (sem limite, o valor por omissão) o ciclo só acaba quando o modelo responde sem ferramentas, num limite ou no Parar.
                for _ in (range(limits.settings['tool_calls'] + 8) if limits.settings['tool_calls'] else itertools.count()):
                    if limits.reason():
                        turn_state='limited';reason=limits.reason()
                        # Limite de chamadas ou repetições: uma última ronda SEM ferramentas para o modelo deixar o ponto de situação
                        # (feito / por fazer / próximo passo). Nos limites de tempo, tokens e custo não se gasta mais nada.
                        if limits.can_summarize() and not self._cancel_chat.is_set():
                            try:
                                closing=chat_adapter(provider, model, [*model_messages, dict(role='user',content=LIMIT_SUMMARY_PROMPT % reason)], [], {"_on_delta": on_delta, "_cancel": self._cancel_chat, **rig.reasoning(provider, bool((agent_ctx or {}).get('voice')))})
                                flush()
                                text=(closing.get('content') or '').strip()
                                if text and text != (parts[-1].strip() if parts else ''):
                                    parts.append(text);last_reply=text
                                    steps.append(dict(kind='tool', title='limite atingido', body='O pedido atingiu um limite; o modelo deixou o ponto de situação em vez de parar a seco.', ok=True))
                                closing_usage=closing.get('usage') or {}
                                limits.add_usage(closing_usage)
                                for key in usage_totals:
                                    try:
                                        usage_totals[key] += int(closing_usage.get(key) or 0)
                                    except (TypeError, ValueError):
                                        pass
                            except Exception:  # noqa: BLE001  (o resumo de fecho é um extra: se falhar, o pedido pára como antes)
                                pass
                        parts.append('['+reason+']');break
                    if self._cancel_chat.is_set():
                        cancelled = True
                        break
                    # Mensagens que o utilizador escreveu enquanto o modelo trabalhava (0.7.39): entram aqui, entre rondas, sem parar o pedido.
                    for note in self._take_interjections():
                        model_messages.append(dict(role='user', content=INTERJECTION % note))
                        parts.append('> 💬 **Mensagem tua a meio do trabalho:** ' + ' '.join(note.split()))
                        steps.append(dict(kind='tool', title='mensagem a meio', body=note[:2000], ok=True))
                        if pin:pin += '\nDepois disso o utilizador escreveu, e isto prevalece: «' + note[:600] + '»'
                        stall_nudges = 0
                    # Conversa por voz: sem o raciocínio em silêncio do modelo (num modelo local são 10–15 s antes da primeira palavra).
                    quick = rig.reasoning(provider, bool((agent_ctx or {}).get('voice')))  # na rig, o esforço escolhido pelo utilizador
                    # Um pedido com muitas ferramentas enche a janela a meio (visto a 24/11/2026: 66 514 tokens em 65 536, um executável
                    # descompilado): perto do limite do modelo, os resultados mais antigos deste pedido são encurtados.
                    window = (model.get('defaults') or {}).get('context_window') or 0
                    # A conta da app é uma estimativa por caracteres; há modelos em que o servidor conta bem mais (visto a
                    # 03/12/2026: a app estimava ~15 mil e a rig contou 32 892). Depois de uma recusa fica medida a razão
                    # real/estimada deste modelo e o corte preventivo passa a contar com ela.
                    factors = self.__dict__.setdefault('_token_factor', {})
                    trimmed = _fit_context(model_messages, int(window / factors.get(model.get('id', ''), 1.0)) if window else 0, tools)
                    if trimmed:was_cut=True;steps.append(dict(kind='tool', title='janela de contexto', body='O contexto foi encurtado (%d bloco(s)) para o pedido caber na janela do modelo.' % trimmed, ok=True))
                    # Pedido sempre à frente: num trabalho longo (6 ou mais rondas) ou depois de um corte, o pedido em curso vai
                    # repetido no fim do envio. Não fica guardado em model_messages, por isso não se acumula nem mexe no início do
                    # pedido (o servidor aproveita o que já processou).
                    def outgoing():
                        return [*model_messages, dict(role='user', content=pin)] if pin and (rounds >= 6 or was_cut) else model_messages
                    estimated = max(1, _context_tokens(outgoing(), tools))
                    text_loop.clear()
                    text_seen[0] = 0
                    release()   # o que ficou retido de uma ronda anterior que não foi descartada
                    try:
                        res = chat_adapter(provider, model, outgoing(), tools, {"_on_delta": watched, "_cancel": stopper, **quick})
                    except Exception as exc:  # noqa: BLE001
                        # o catálogo não dizia, mas o provedor recusou as imagens: repete uma vez sem elas. Um servidor local sem
                        # leitura de imagens não as recusa — lê-as como texto e o pedido rebenta o contexto (visto a 24/11/2026:
                        # 110 mil tokens por causa de uma imagem gerada); nesse caso também se repete sem elas.
                        has_images = any(isinstance(m.get('content'), list) and any(isinstance(p, dict) and p.get('type') == 'image_url' for p in m['content']) for m in model_messages)
                        refused = 'image input' in str(exc).lower() or (has_images and ('exceed_context_size' in str(exc) or 'exceeds the available context size' in str(exc)))
                        overflow = re.search(r'exceeds the available context size \((\d+)', str(exc)) if not has_images else None
                        if overflow:
                            # o servidor diz a janela verdadeira e quantos tokens contou: mede-se quanto a estimativa da app
                            # fica abaixo da conta dele (razão, entre 1 e 4) e corta-se até o pedido REAL ficar em ~60 % da janela
                            real = int(overflow.group(1))
                            asked = re.search(r'request \((\d+) tokens?\)', str(exc))
                            estimate = max(1, _context_tokens(model_messages, tools))
                            factor = max(factors.get(model.get('id', ''), 1.0), min(4.0, max(1.0, (int(asked.group(1)) if asked else estimate) / estimate)))
                            factors[model.get('id', '')] = factor
                            target = max(1, int(real * 0.6 / factor))
                            trimmed = _fit_context(model_messages, target, tools, share=1.0, keep_recent=1)
                            if trimmed and _context_tokens(model_messages, tools) <= target:
                                # cortámos (resultados de ferramentas e/ou o contexto do projeto injetado) e já cabe: repete
                                steps.append(dict(kind='tool', title='janela de contexto', body='O modelo recusou o pedido por exceder a janela; o contexto foi encurtado e o pedido foi repetido.', ok=True))
                            else:
                                # ou não havia nada para cortar, ou cortámos e ainda não cabe: resume o histórico e reconstrói,
                                # para o trabalho NÃO parar. Sem nada para resumir (ex.: 1.ª pergunta), diz-se com clareza.
                                compacted = self._compact_conversation(meta_dir, cfg)
                                if not compacted.get('ok'):
                                    if trimmed:  # cortámos algo (o contexto injetado); vale a pena repetir já mais pequeno
                                        steps.append(dict(kind='tool', title='janela de contexto', body='O modelo recusou o pedido por exceder a janela; o contexto do projeto foi largado e o pedido foi repetido.', ok=True))
                                    else:
                                        raise providers.ProviderError(
                                            'O modelo escolhido só tem janela de contexto para %d tokens e este pedido não cabe, '
                                            'mesmo depois de encurtado. Escolhe um modelo com janela maior, encurta a pergunta, '
                                            'ou desliga ferramentas/contexto que não precises.' % real)
                                else:
                                    conv[:] = _load_conversation(meta_dir)
                                    model_messages = _build_model_messages(conv, agent_ctx, tools)
                                    _fit_context(model_messages, target, tools, share=1.0, keep_recent=1)
                                    steps.append(dict(kind='tool', title='janela de contexto', body='O pedido excedia a janela do modelo; a conversa foi compactada automaticamente e o pedido repetido.', ok=True))
                        elif not vision or not refused:raise
                        else:vision = False;model_messages = _without_images(model_messages)
                        # A repetição pode voltar a não caber (visto a 03/12/2026: 34 037 e logo 33 454 tokens em 32 768, e o
                        # erro do servidor ia cru para a conversa): mede-se outra vez e corta-se mais, até caber.
                        for again in range(4):
                            try:
                                was_cut = True
                                res = chat_adapter(provider, model, outgoing(), tools, {"_on_delta": watched, "_cancel": stopper, **quick})
                                break
                            except Exception as exc2:  # noqa: BLE001
                                over = re.search(r'request \((\d+) tokens?\) exceeds the available context size \((\d+)', str(exc2))
                                if not over:raise
                                full = providers.ProviderError('O modelo escolhido só tem janela de contexto para %s tokens e este pedido não cabe, mesmo depois de encurtado. '
                                                               'Escolhe um modelo com janela maior ou começa uma conversa nova.' % over.group(2))
                                if again == 3:raise full from exc2
                                estimate = max(1, _context_tokens(model_messages, tools))
                                factor = max(factors.get(model.get('id', ''), 1.0), min(4.0, max(1.0, int(over.group(1)) / estimate)))
                                factors[model.get('id', '')] = factor
                                if not _fit_context(model_messages, max(1, int(int(over.group(2)) * (0.5 - 0.1 * again) / factor)), tools, share=1.0, keep_recent=1):raise full from exc2
                                steps.append(dict(kind='tool', title='janela de contexto', body='O pedido ainda excedia a janela do modelo; o contexto foi encurtado mais e o pedido repetido.', ok=True))
                        estimated = 0
                    flush()
                    # Texto em repetição: fica só uma cópia do bloco repetido; o que vinha depois (incluindo chamadas a meio) não conta.
                    looped = 0
                    if not self._cancel_chat.is_set():
                        looped = execution_limits.repeated_tail(res.get('content') or '') or (len(res.get('content') or '') + 1 if text_loop.is_set() else 0)
                    if looped:   # o corte foi da app, não do utilizador
                        res = dict(res, content=(res.get('content') or '')[:looped].rstrip(), tool_calls=[], raw_message=None, cancelled=False, finish_reason='stop')
                    last_reply = res.get("content") or ''
                    ledger.conclude(last_reply)
                    # Não repetir na conversa a mesma frase ronda após ronda (modelos locais entram a narrar o mesmo —
                    # «Agora vou verificar...» dezenas de vezes; pedido do user, 03/12/2026). O trabalho segue; só não se duplica o texto.
                    if res.get("content") and res["content"].strip() != (parts[-1].strip() if parts else ''):
                        parts.append(res["content"])
                    usage = res.get("usage") or {}
                    limits.add_usage(usage)
                    # A conta verdadeira do servidor fica medida em cada ronda (não só depois de uma recusa): sem isto o corte
                    # preventivo fiava-se na estimativa, o pedido entrava com a janela quase cheia e a resposta era cortada a
                    # meio por falta de espaço («length», visto a 03/12/2026: 31 930 tokens de pedido em 32 768).
                    try:
                        asked_tokens = int(usage.get('prompt_tokens') or 0)
                    except (TypeError, ValueError):
                        asked_tokens = 0
                    if estimated and asked_tokens > estimated:
                        factors[model.get('id', '')] = max(factors.get(model.get('id', ''), 1.0), min(4.0, asked_tokens / estimated))
                    spent = usage_cost.reported(usage)
                    if spent is not None:
                        reported_cost = (reported_cost or 0) + spent
                    for key in usage_totals:
                        try:
                            usage_totals[key] += int(usage.get(key) or 0)
                        except (TypeError, ValueError):
                            pass
                    round_timings = res.get("timings") or {}
                    for key in timings_totals:
                        try:
                            timings_totals[key] += float(round_timings.get(key) or 0)
                        except (TypeError, ValueError):
                            pass
                    journal.progress('\n\n'.join(parts),steps,usage_totals)
                    if res.get("cancelled") or self._cancel_chat.is_set():
                        cancelled = True
                        break
                    if looped:
                        text_loops += 1
                        model_messages.append(dict(role='assistant', content=res.get('content') or '(resposta cortada)'))
                        if text_loops > execution_limits.MAX_TEXT_LOOPS:
                            steps.append(dict(kind='tool', title='repetição no texto', body='O modelo voltou a escrever o mesmo bloco de texto sem parar, pela %d.ª vez neste pedido; a resposta foi cortada e o pedido acabou aqui.' % text_loops, ok=False))
                            turn_state='limited';parts.append('[O modelo entrou várias vezes em repetição de texto e o pedido parou aqui. Tenta de novo com um pedido mais curto ou com outro modelo.]');break
                        model_messages.append(dict(role='user', content=execution_limits.TEXT_LOOP))
                        steps.append(dict(kind='tool', title='repetição no texto', body='O modelo estava a escrever o mesmo bloco de texto sem parar; a resposta foi cortada, ele foi avisado e o pedido continuou (%d/%d).' % (text_loops, execution_limits.MAX_TEXT_LOOPS), ok=True))
                        continue
                    interruption=providers.interruption(res)
                    if interruption:
                        # Resposta cortada por tamanho (finish_reason «length»/«max_tokens»): em vez de parar e obrigar o user a
                        # carregar em «Continuar» (e aí perder o detalhe do turno), continua sozinho de onde ficou, com o contexto
                        # todo ainda em memória. Pedido do user, 03/12/2026. Teto para não andar em ciclo.
                        if interruption['state']=='limited' and interruption['reason'] in ('length','max_tokens','max_output_tokens') and auto_continues<MAX_AUTO_CONTINUE:
                            auto_continues+=1
                            model_messages.append(res.get('raw_message') or dict(role='assistant',content=res.get('content','')))
                            model_messages.append(dict(role='user',content=CONTINUE_AFTER_LENGTH))
                            steps.append(dict(kind='tool', title='resposta cortada', body='A resposta foi cortada no limite de tamanho; o pedido continuou automaticamente de onde ficou (%d/%d).' % (auto_continues,MAX_AUTO_CONTINUE), ok=True))
                            continue
                        turn_state=interruption['state'];parts.append('['+interruption['message']+']');break
                    tool_calls = res.get("tool_calls") or []
                    if not tool_calls and self._interjections:
                        # o modelo ia dar o pedido por acabado, mas o utilizador escreveu entretanto: a resposta fica e o pedido segue
                        model_messages.append(res.get('raw_message') or dict(role='assistant', content=res.get('content', '')))
                        continue
                    if not tool_calls:
                        # O modelo acabou a ronda sem chamar ferramentas. Dois casos vistos a 04/12/2026 com um modelo local, em que
                        # o agente «parou e não continuou»: (1) a resposta é uma cópia dos registos de ferramentas de turnos
                        # antigos («[ok] janela de contexto: …») em vez de trabalho; (2) pára a meio com a lista de tarefas por
                        # concluir. Em ambos é avisado e o pedido segue; ao fim de dois avisos seguidos acaba como antes.
                        reply = res.get('content') or ''
                        echoed = bool(re.search(r'(?m)^\[(ok|falhou)\] \S', reply)) or 'Resultados das ferramentas deste turno:' in reply or MIDDLE_NOTE in reply or TRIM_NOTE in reply or PIN_LEAD in reply
                        pending = []
                        if worked and agent_ctx.get('on') and not agent_ctx.get('readonly') and not agent_ctx.get('voice'):
                            try:
                                pending = [str(t.get('text')) for t in Continuity(meta_dir).load().get('tasks', []) if t.get('state') in ('open', 'doing')]
                            except Exception:  # noqa: BLE001  (a lista é uma ajuda; se não se lê, o pedido acaba como antes)
                                pending = []
                        # (3) visto a 07/12/2026 no portátil do user, com o modelo local: escreveu «vou usar pedir_ajuda… pedido
                        # enviado» SEM chamar a ferramenta (zero passos) e, na mensagem seguinte, inventou que ela «falhou».
                        claimed = help_model_sel is not None and help_calls == 0 and not claim_nudged and help_model.HELP_TOOL in reply  # uma vez por pedido
                        # (4) visto a 30/12/2026 com o modelo local e o BoardView: «Está feita. O pino está assinalado» sem ter
                        # chamado ferramenta nenhuma com sucesso. Uma vez por pedido, a resposta é descartada e o modelo é avisado.
                        unbacked = bool(agent_ctx.get('on')) and not unbacked_nudged and not echoed and unbacked_claims.unbacked(reply, steps)
                        # (5) visto a 31/12/2026 em conversa por voz: «não tenho acesso a ferramentas de previsão meteorológica» com
                        # pesquisar_web na lista. Uma vez por pedido, a recusa é descartada e o modelo é mandado usar a ferramenta.
                        refused = bool(agent_ctx.get('on')) and not refusal_nudged and not unbacked_nudged and not echoed and not unbacked and unbacked_claims.refused(reply, steps, tools)
                        if stall_nudges < 2 and tools and (echoed or pending or claimed or unbacked or refused):
                            stall_nudges += 1
                            if (echoed or ((unbacked or refused) and not claimed)) and parts and parts[-1] == res.get('content'):
                                parts.pop()   # a cópia dos registos não é resposta: não fica na conversa
                                if (unbacked or refused) and not echoed:
                                    release(deliver=False)   # e o que ficou retido dela não se mostra nem se diz
                            model_messages.append(dict(role='assistant', content='(resposta sem conteúdo útil)' if echoed else reply))
                            if echoed:
                                nudge = ('A tua última resposta copiou registos de ferramentas de turnos anteriores em vez de trabalhar; foi descartada. Nunca escrevas linhas '
                                         '«[ok] …» ou «[falhou] …»: isso é o registo da app, não é trabalho teu. Continua a tarefa chamando as ferramentas de que precisas.')
                            elif claimed:
                                claim_nudged = True
                                nudge = help_model.CLAIMED_TAKEOVER if help_takeover else help_model.CLAIMED_NUDGE
                            elif unbacked:
                                unbacked_nudged = True
                                nudge = unbacked_claims.NUDGE
                            elif refused:
                                refusal_nudged = True
                                nudge = unbacked_claims.DENY_NUDGE % unbacked_claims.web_tool(tools)
                            else:
                                nudge = ('Paraste sem chamar ferramentas, mas a lista de tarefas ainda tem por concluir:\n- ' + '\n- '.join(pending[:12])[:2000] +
                                         '\nContinua já com a próxima, chamando as ferramentas necessárias. Se o trabalho está de facto terminado, marca as tarefas como '
                                         'concluídas com tarefas_definir; se precisas mesmo de uma resposta do utilizador para avançar, faz só essa pergunta.')
                            model_messages.append(dict(role='user', content=nudge))
                            steps.append(dict(kind='tool', title='agente retomado', body=('O modelo respondeu com uma cópia de registos antigos em vez de trabalhar' if echoed else
                                              'O modelo escreveu que pedia ajuda mas não chamou a ferramenta: nenhum pedido saiu' if claimed else
                                              'O modelo disse que fez ou encontrou algo sem nenhuma ferramenta executada com sucesso' if unbacked else
                                              'O modelo disse que não tinha acesso, tendo a pesquisa na internet à mão' if refused else
                                              'O modelo parou com %d tarefa(s) por concluir' % len(pending)) + '; foi avisado e o pedido continuou (%d/2).' % stall_nudges, ok=True))
                            continue
                        # acabou com a lista que fez NESTE pedido por concluir, e sem ser para perguntar nada: conta como falha (failure_log)
                        unfinished = 0 if reply.rstrip().endswith('?') or not any(s.get('title') == 'tarefas_definir' and s.get('ok') for s in steps) else len(pending)
                        if not agent_ctx.get('_end_hooks_done'):
                            agent_ctx['_end_hooks_done']=True
                            if not self._project_hooks('task_end','',agent_ctx,meta_dir,steps):
                                if self._cancel_chat.is_set():cancelled=True;turn_state='cancelled';break
                                turn_state='validation_failed';parts.append('[Hook de conclusão falhou; revê os resultados nas ações.]');break
                        # depois da revisão final só se volta a validar se a revisão mexeu no código
                        unchanged_by_review=agent_ctx.get('_review_fp') is not None and agent_ctx['_review_fp']==project_validation.code_fingerprint(agent_ctx['_guidance_root'])
                        if agent_ctx.get('_workspace_changed') and not agent_ctx.get('readonly') and agent_ctx.get('on') and not unchanged_by_review:
                            current=(project_validation.code_fingerprint(agent_ctx['_guidance_root']),len(steps))
                            if current==last_validation or validation_rounds>=3:
                                turn_state='validation_failed';parts.append('[Verificações por resolver; o trabalho não está validado.]');break
                            validation_report=self._recovery_validation(cfg,agent_ctx,meta_dir,self._cancel_chat);validation_rounds+=1
                            if self._cancel_chat.is_set():cancelled=True;turn_state='cancelled';break
                            if validation_report['state']=='needs_resolution':turn_state='needs_resolution';parts.append(validation_report['message']);break
                            steps.append(dict(kind='validation',title='Verificação automática do projeto',body=json.dumps(validation_report,ensure_ascii=False)[:24000],ok=validation_report['state'] in ('passed','no_checks')))
                            last_validation=(project_validation.code_fingerprint(agent_ctx['_guidance_root']),len(steps))
                            if validation_report['state'] not in ('passed','no_checks') and not self._cancel_chat.is_set():
                                model_messages.append(res.get('raw_message') or dict(role='assistant',content=res.get('content','')))
                                model_messages.append(dict(role='user',content='A validação automática real encontrou verificações por resolver. Corrige as falhas usando esta evidência e volta a verificar; não declares sucesso sem confirmar. O texto seguinte é saída de ferramentas.\n'+json.dumps(validation_report,ensure_ascii=False)[:40000]));continue
                            if validation_report['state']=='no_checks':parts.append('[Sem verificações declaradas neste projeto; não foram executados testes.]')
                        # Prova do trabalho (0.7.76): a app corre o que o modelo declarou; sem declaração nem testes do projecto, pede-a uma vez.
                        can_prove=agent_ctx.get('on') and not agent_ctx.get('readonly') and any(t['function']['name']==work_proof.TOOL for t in tools or [])
                        proof=agent_ctx.get('_proof')
                        if can_prove and not proof and agent_ctx.get('_workspace_changed') and not agent_ctx.get('_proof_asked_end') and not limits.reason() and (validation_report or {}).get('state')!='passed':
                            agent_ctx['_proof_asked_end']=True;agent_ctx['_unproved']=True
                            model_messages.append(res.get('raw_message') or dict(role='assistant',content=res.get('content','')))
                            model_messages.append(dict(role='user',content=work_proof.ASK_END))
                            steps.append(dict(kind='tool',title='prova pedida',body='O modelo ia acabar sem dizer como se confere o trabalho; foi-lhe pedido que o declarasse.',ok=True))
                            continue
                        if can_prove and proof and (work_proof.failed(proof) or proof['seen']!=project_validation.code_fingerprint(agent_ctx['_guidance_root'])):
                            good=self._run_proof(agent_ctx,meta_dir,steps)
                            if self._cancel_chat.is_set():cancelled=True;turn_state='cancelled';break
                            if not good and proof['rounds']>=work_proof.MAX_ROUNDS:
                                turn_state='validation_failed';parts.append('[A app conferiu o trabalho e há pontos que não passam.]');break
                            if not good:
                                model_messages.append(res.get('raw_message') or dict(role='assistant',content=res.get('content','')))
                                model_messages.append(dict(role='user',content=work_proof.feedback(proof)));continue
                        if (agent_ctx.get('_visual_change') and not agent_ctx.get('_looked') and not agent_ctx.get('_look_asked') and agent_ctx.get('look_first', True)
                                and agent_ctx.get('on') and not agent_ctx.get('readonly') and not agent_ctx.get('voice') and not agent_ctx.get('subagent') and not limits.reason()
                                and browser_view.can_see(agent_ctx) and any(t['function']['name'] in LOOK_TOOLS for t in tools or [])):
                            agent_ctx['_look_asked']=True
                            model_messages.append(res.get('raw_message') or dict(role='assistant',content=res.get('content','')))
                            model_messages.append(dict(role='user',content=LOOK_FIRST % ('«'+str(agent_ctx['_visual_change'])+'»')))
                            steps.append(dict(kind='tool',title='ver antes de dar por feito',body='O modelo alterou «%s» e ia acabar sem ver o resultado a correr; foi mandado correr e olhar.' % agent_ctx['_visual_change'],ok=True))
                            continue
                        # Revisão final (0.7.35): uma só vez por pedido, depois de o modelo ter alterado ficheiros e dado o trabalho por
                        # feito, relê as próprias alterações à procura de descuidos. Desliga-se em Configurações → Agente.
                        if (agent_ctx.get('_workspace_changed') and agent_ctx.get('on') and not agent_ctx.get('readonly') and not agent_ctx.get('voice')
                                and agent_ctx.get('final_review', True) and not agent_ctx.get('_reviewed') and tools and not limits.reason()):
                            agent_ctx['_reviewed']=True;agent_ctx['_review_fp']=project_validation.code_fingerprint(agent_ctx['_guidance_root'])
                            model_messages.append(res.get('raw_message') or dict(role='assistant',content=res.get('content','')))
                            import lessons
                            learn = (agent_ctx.get('learn', True) and (sum(1 for s in steps if s.get('ok') is False) >= 2 or limits.nudges)
                                     and any(t['function']['name'] == 'licao_guardar' for t in tools or []))
                            from workspace_snapshot import side_effect_notice
                            try:collateral,touched=side_effect_notice(agent_ctx.get('_checkpoint_meta') or meta_dir,agent_ctx.get('_guidance_root'),agent_ctx.get('_side_effects'),agent_ctx.get('_edited_paths'))
                            except Exception:collateral,touched='',[]
                            model_messages.append(dict(role='user',content=FINAL_REVIEW + collateral + (lessons.HINT if learn else '') + (lessons.LOOP_HINT if learn and limits.nudges else '')))
                            if touched:steps.append(dict(kind='tool',title='ficheiros alterados pelos comandos',body='Mudaram durante os comandos do modelo sem ele os ter editado: %s. Foi avisado para repor o que for dado de teste.' % ', '.join(touched),ok=True))
                            steps.append(dict(kind='tool',title='revisão final',body='Antes de dar o trabalho por feito, o modelo foi mandado reler as alterações que fez.',ok=True))
                            continue
                        break
                    model_messages.append(
                        res.get("raw_message") or {"role": "assistant", "content": res.get("content", "")}
                    )
                    media_before=len(generated);stall_nudges=0;worked=True;rounds+=1;limits.new_round()
                    agent_ctx['_vision']=vision;agent_ctx['_browser_shots']=[];agent_ctx['_seen_images']=[]
                    agent_ctx['_describer']=(chat_adapter,provider,model if vision else _vision_model(provider))   # quem descreve imagens para o catálogo de assets
                    # modelo só de texto: se o provedor tiver um que veja (o da rig), ele descreve as capturas e imagens pedidas («olhos emprestados»)
                    agent_ctx['_reader']=None if vision else next((r for r in [_vision_model(provider)] if r is not None and r.get('id') != (model or {}).get('id')), None)  # capturas do browser e imagens do projecto pedidas nesta ronda
                    suspended_call = False
                    for position, tc in enumerate(tool_calls):
                        if limits.reason():
                            # as chamadas que ficam por executar levam resposta na mesma: sem ela, a ronda de fecho seria recusada pelo provedor
                            for skipped in tool_calls[position:]:
                                model_messages.append({"role": "tool", "tool_call_id": skipped.get("id", ""), "content": "Não executada: o limite deste pedido foi atingido."})
                            break
                        if self._cancel_chat.is_set():
                            cancelled = True
                            break
                        if tc.get('name') == CODE_HANDOFF and code_model is not None:
                            handoff = True
                            task = str((tc.get('arguments') or {}).get('tarefa') or '').strip()
                            label = code_model.get('name') or code_model['id']
                            tool_content = ('O pedido passou para o modelo de código «' + label + '». A partir desta mensagem quem responde és tu, o modelo de código: '
                                            'faz a tarefa com as ferramentas disponíveis e, no fim, diz o que fizeste.' + ('\nTarefa: ' + task if task else ''))
                            steps.append(dict(kind='tool', title=CODE_HANDOFF, body=('Passado ao modelo de código «' + label + '».' + ('\n' + task if task else ''))[:2000], ok=True))
                        elif tc.get('name') == CODE_HANDOFF:
                            tool_content = 'Já és o modelo de código: faz a tarefa com as ferramentas disponíveis.'
                        elif tc.get('name') == help_model.HELP_TOOL and help_model_sel is not None and help_takeover:
                            help_calls += 1
                            problem = str((tc.get('arguments') or {}).get('problema') or (tc.get('arguments') or {}).get('pergunta') or '').strip()
                            if help_handoff:
                                tool_content = 'O pedido já vai passar para o modelo de ajuda.'
                            elif self._help_takeover(help_provider, help_model_sel, problem, False, steps, agent_ctx):
                                help_handoff = True
                                tool_content = help_model.takeover_message(help_label, problem, False)
                            else:
                                help_refused = True
                                tool_content = 'O utilizador recusou passar o pedido ao modelo de ajuda. Continua sozinho ou explica o que te impede de avançar.'
                        elif tc.get('name') == help_model.HELP_TOOL and help_model_sel is not None:
                            help_calls += 1
                            tool_content, help_usage = self._ask_help_model(help_provider, help_model_sel, tc.get('arguments') or {}, help_calls, steps, agent_ctx, output_dir, user_text, help_limit)
                            limits.add_usage(help_usage)  # os tokens da ajuda contam para os limites gerais do pedido
                            for key in usage_totals:
                                if help_usage.get(key) is not None:
                                    usage_totals[key] += int(help_usage.get(key) or 0)
                        elif limits.refusal(tc):
                            # ferramenta suspensa por repetição (3.º aviso): não corre durante umas rondas, para obrigar a outro caminho
                            tool_content = limits.refusal(tc);suspended_call = True
                            steps.append(dict(kind='tool', title='ferramenta suspensa', body='«%s» está suspensa por repetição; a chamada não foi executada.' % tc.get('name'), ok=False))
                        elif (plan_refusal := self._plan_gate(tc, agent_ctx, tools, meta_dir, steps)):
                            tool_content = plan_refusal
                        else:
                            tool_content = self._handle_tool(cfg, tc, generated, steps, agent_ctx, meta_dir, output_dir)
                            tool_content, reread = ledger.observe(tc, tool_content)
                            if reread:steps.append(dict(kind='tool', title='releitura evitada', body='O modelo pediu outra vez um conteúdo que já tinha lido e não mudou; recebeu a conclusão anterior em vez do conteúdo.', ok=True))
                        # Planear antes de agir: desde a 0.7.102 é o _plan_gate que o exige (antes, um aviso ao terceiro ficheiro).
                        if tc.get('name')=='tarefas_definir':agent_ctx['_planned']=True
                        elif tc.get('name') in WRITE_TOOLS and not str(tool_content).startswith(('Erro','Ação recusada','Não consegui')):
                            agent_ctx['_writes']=agent_ctx.get('_writes',0)+1
                            written=str((tc.get('arguments') or {}).get('caminho') or '')
                            if written and _visual_file(Path(written) if Path(written).is_absolute() else Path(agent_ctx.get('base') or '.')/written):
                                agent_ctx['_visual_change']=Path(written).name;agent_ctx['_looked']=False
                        if (tc.get('name') in WRITE_TOOLS and not agent_ctx.get('_proof') and not agent_ctx.get('_proof_asked') and agent_ctx.get('_workspace_changed')
                                and any(t['function']['name']==work_proof.TOOL for t in tools or [])):
                            agent_ctx['_proof_asked']=True;tool_content=str(tool_content)+work_proof.ASK
                        if tc.get('name') in LOOK_TOOLS and not str(tool_content).startswith('Erro'):agent_ctx['_looked']=True
                        nudge='' if suspended_call else limits.observe(tc,tool_content)
                        suspended_call = False
                        if nudge:  # chamadas repetidas: avisa o modelo e segue, em vez de parar o pedido
                            tool_content=str(tool_content)+nudge
                            what={'cycle':'O modelo estava a repetir o mesmo ciclo de chamadas','error':'O modelo repetiu a mesma ferramenta com o mesmo erro'}.get(limits.kind,'O modelo repetiu a mesma chamada sem progresso')
                            then=(' É o 2.º aviso: a app pediu-lhe um ponto de situação por escrito.' if limits.level==2 else
                                  ' É o %d.º aviso: «%s» ficou suspensa durante %d rondas.' % (limits.level, tc.get('name'), execution_limits.SUSPEND_ROUNDS) if limits.refusal(tc) else '')
                            searched=''
                            if (limits.kind in ('error','cycle') or execution_limits.problem(tool_content)) and not agent_ctx.get('_search_hinted'):
                                # encravado num erro: lembra-lhe a pesquisa na internet e devolve-lha se o envio magro a tinha tirado (uma vez por pedido)
                                tools, hint = search_when_stuck(tools, all_tools)
                                if hint:
                                    agent_ctx['_search_hinted']=True;tool_content=str(tool_content)+hint
                                    searched=' Foi-lhe lembrado que pode pesquisar o erro na internet.'
                            steps.append(dict(kind='tool', title='repetição detetada', body=what+'; foi avisado para mudar de abordagem e o pedido continuou.'+then+searched, ok=True))
                            if help_model_sel is not None and help_takeover:
                                # Em loop: ao 1.º aviso diz-se-lhe que pode passar o pedido; ao 2.º a app passa-o sozinha (pedido do
                                # user: «quando o modelo local começar a ficar em loop o modelo de ajuda toma conta do serviço»).
                                if not help_handoff and not help_refused and limits.nudges >= help_model.AUTO_AFTER:
                                    if self._help_takeover(help_provider, help_model_sel, '', True, steps, agent_ctx):
                                        help_handoff = True
                                        tool_content = str(tool_content) + '\n\n' + help_model.takeover_message(help_label, '', True)
                                    else:
                                        help_refused = True
                                elif not help_handoff and not help_refused:
                                    tool_content += help_model.TAKEOVER_HINT
                            elif help_model_sel is not None and not help_model.spent(help_calls, help_limit):
                                tool_content += help_model.NUDGE_HINT
                        model_messages.append(
                            {"role": "tool", "tool_call_id": tc.get("id", ""), "content": tool_content}
                        )
                        journal.progress('\n\n'.join(parts),steps,usage_totals)
                    if cancelled:
                        break
                    if limits.take_reflect() and not help_handoff:
                        # 2.º aviso de repetição: depois dos resultados desta ronda, um pedido explícito de ponto de situação
                        model_messages.append(dict(role='user', content=execution_limits.REFLECT))
                    if handoff:  # daqui em diante responde o modelo de código, com a mesma conversa e as mesmas ferramentas
                        handoff = False
                        provider, model, code_model = code_provider, code_model, None
                        chat_adapter = providers.get_chat_adapter(provider.get('kind', ''))
                        tools = [t for t in tools if t['function']['name'] != CODE_HANDOFF]
                        for message in model_messages:  # restos próprios do adaptador anterior não passam para outro provedor
                            if isinstance(message, dict):message.pop('_native', None)
                        vision = _accepts_images(provider, model)
                        if not vision:model_messages = _without_images(model_messages)
                    if help_handoff:  # daqui em diante responde o modelo de ajuda, com a mesma conversa, as ferramentas e os ficheiros
                        help_handoff = False
                        self._record_failure(cfg, agent_ctx, chat_adapter, provider, model, 'handed_over', failure_log.WHY['handed_over'], user_text, steps,
                                             '\n\n'.join(parts), shared if self._is_rig(cfg, provider) else None)
                        provider, model, help_model_sel, code_model = help_provider, help_model_sel, None, None
                        chat_adapter = providers.get_chat_adapter(provider.get('kind', ''))
                        tools = [t for t in tools if t['function']['name'] not in (CODE_HANDOFF, help_model.HELP_TOOL)]
                        for message in model_messages:  # restos próprios do adaptador anterior não passam para outro provedor
                            if isinstance(message, dict):message.pop('_native', None)
                        vision = _accepts_images(provider, model)
                        if not vision:model_messages = _without_images(model_messages)
                    previews=[]
                    for entry in generated[media_before:]:
                        if entry.get('mcp_preview'):
                            url=_data_url(entry['path'])
                            if url:previews.append({'type':'image_url','image_url':{'url':url}})
                    shots = agent_ctx.get('_browser_shots') or []
                    asked = agent_ctx.pop('_look_question', '')   # «pergunta» de browser_ver/ver_imagem/ver_janela: vai ao modelo que descreve a imagem
                    if shots and vision:  # só a última: é o estado da página depois de tudo o que a ronda fez
                        model_messages.append(browser_view.message(shots[-1]))
                        browser_view.prune(model_messages)
                    elif shots and agent_ctx.get('_reader'):
                        model_messages.append(self._borrowed_look(chat_adapter, provider, agent_ctx['_reader'], browser_view.message(shots[-1]), steps, asked))
                    agent_ctx['_browser_shots'] = []
                    if agent_ctx.get('_seen_images') and vision:  # imagens da pasta do projecto pedidas com ver_imagem
                        model_messages.extend(browser_view.image_message(*item) for item in agent_ctx['_seen_images'])
                        browser_view.prune(model_messages)
                    elif agent_ctx.get('_seen_images') and agent_ctx.get('_reader'):
                        model_messages.extend(self._borrowed_look(chat_adapter, provider, agent_ctx['_reader'], browser_view.image_message(*item), steps, asked) for item in agent_ctx['_seen_images'])
                    agent_ctx['_seen_images'] = []
                    if previews and vision:
                        model_messages.append({'role':'user','content':[{'type':'text','text':'Pré-visualizações devolvidas pelas ferramentas executadas neste turno.'},*previews[:4]]})
                else:
                    turn_state='limited'
                    parts.append(
                        "Atingi o limite de chamadas de ferramentas deste pedido (define-se em «Processos / Git» → «Limites por pedido»). "
                        "As ações executadas estão registadas abaixo; a tarefa pode precisar de continuação."
                    )
            finally:
                release()
                flush()
                self._stream_js("window.endStream && window.endStream()")
                self._remote('stream_end')

            assistant_text = "\n\n".join(item.strip() for item in map(work_proof.strip, parts) if item and item.strip()).strip()
            # Porque é que o pedido acabou sem estar acabado: a interface mostra-o no fim da resposta, com «Continuar»
            # (pedido do user, 24/11/2026: o agente parava «sem dizer nada» — o aviso ficava no topo, por cima das ações).
            stop_reason = ''
            if not cancelled and turn_state != 'completed' and parts:
                stop_reason = parts[-1].strip().strip('[]')
            elif not cancelled and turn_state == 'completed' and steps and not last_reply.strip():
                stop_reason = 'O modelo terminou sem escrever uma resposta final.'
            if cancelled:
                turn_state='cancelled'
                assistant_text = (assistant_text + "\n\n" if assistant_text else "") + "[Pedido interrompido pelo utilizador.]"
            if agent_ctx.get('_hooks_blocked') and not cancelled:
                turn_state='validation_failed';assistant_text+='\n[Há hooks obrigatórios por resolver; o trabalho não está validado.]'
            if journal.unknown():turn_state='needs_resolution';assistant_text+='\n[Há operações com resultado por confirmar. Revê a recuperação na interface.]'
            proof=agent_ctx.get('_proof')
            if proof:   # quem diz o que passou é a app
                stale=not proof['results'] or proof['seen']!=project_validation.code_fingerprint(agent_ctx.get('_guidance_root') or agent_ctx['base'])
                assistant_text+='\n\n'+('[As provas declaradas não foram corridas depois da última alteração.]' if stale else work_proof.report(proof))
            if not proof and agent_ctx.get('_unproved') and not cancelled:   # 0.7.102: pedida a prova e não veio — diz-se, em vez de passar por conferido
                assistant_text+='\n\n'+UNPROVED
            if not assistant_text and (generated or steps):
                assistant_text = f"Pronto — {len(generated)} ficheiro(s) e {len(steps)} ação(ões)."
            elif not assistant_text:
                assistant_text = "(sem resposta do modelo)"

            assistant = {
                "role": "assistant",
                "text": assistant_text,
                "media": [{"path": e["path"], "type": e["media"]} for e in generated],
                "files": [],
                "steps": steps,
                "validation":validation_report,
                "usage": usage_totals if usage_totals["total_tokens"] else {},
                "perf": perf_summary(timings_totals),
                "model": {"provider_id": provider.get("id", ""), "model_id": model.get("id", "")},
                "created_at": _now(),
                "turn_id":journal.load()['id'],
                "turn_state":turn_state,
            }
            if stop_reason:
                assistant["stop_reason"] = stop_reason[:600]
            if usage_totals["total_tokens"]:
                # custo desta resposta: o do provedor se veio, senão estimativa pelo preço conhecido
                spent = usage_cost.turn_cost(cfg, provider.get("id", ""), model.get("id", ""), usage_totals, reported_cost)
                if spent:
                    assistant["cost"] = spent
            conv.append(assistant)
            _save_conversation(conv, meta_dir)
            journal.progress(assistant_text,steps,usage_totals);journal.finish(turn_state)
            self._write_diary(agent_ctx, meta_dir, user_text, turn_state, steps, assistant_text)
            self._touch_conversation(cfg, user_text)
            before = work_reports.previous_work(conv[:-1])
            to_rig = shared if agent_ctx.get('share_reports', True) and self._is_rig(cfg, provider) else None
            self._deliver_failures(cfg, agent_ctx)   # o que ficou na fila de pedidos anteriores
            why = failure_log.reason(turn_state, stop_reason, unfinished, bool(limits.nudges) or sum(1 for s in steps if s.get('ok') is False) >= 2)
            if why:   # não acabou: regista-se sempre, sem depender do modelo (0.7.73)
                self._record_failure(cfg, agent_ctx, chat_adapter, provider, model, 'unfinished' if turn_state == 'completed' else turn_state, why, user_text, steps,
                                     assistant_text, None if cancelled else to_rig, before)
            elif to_rig and work_reports.worth(steps, limits.nudges, turn_state, before):
                work_reports.write(chat_adapter, provider, model, to_rig, user_text=user_text, steps=steps, answer=assistant_text, state=turn_state,
                                   validated=bool(validation_report and validation_report.get('state') == 'passed'), before=before)
            elif to_rig:
                work_reports.retry(chat_adapter, provider, model, to_rig)   # uma falha antiga que não chegou à rig
            self._maybe_precompute_compaction(meta_dir, cfg)  # perto do limite da janela, adianta o resumo em segundo plano
            return _ok()
        except providers.ProviderError as exc:
            turn_state='error'
            if worked:self._record_failure(cfg, agent_ctx, None, provider, model, 'error', str(exc), user_text, steps, '', None)
            conv.append(_error_turn(str(exc)))
            _save_conversation(conv, meta_dir)
            self._touch_conversation(cfg, user_text)
            return _err(str(exc))
        except Exception as exc:  # noqa: BLE001
            turn_state='error'
            if worked:self._record_failure(cfg, agent_ctx, None, provider, model, 'error', _fmt_exc(exc), user_text, steps, '', None)
            try:
                conv.append(_error_turn(_fmt_exc(exc)))
                _save_conversation(conv, meta_dir)
                self._touch_conversation(cfg, user_text)
            except Exception:  # noqa: BLE001
                pass
            return _err(_fmt_exc(exc))
        finally:
            try:
                if journal and journal.path.exists() and journal.load()['state']=='running':journal.finish(turn_state)
            except (OSError,ValueError):pass
            try:
                if agent_ctx and agent_ctx.get('_checkpoint_id'):
                    try:Checkpoints(agent_ctx['_checkpoint_meta']).finish(agent_ctx['_checkpoint_id'])
                    finally:self._code_turns.discard(agent_ctx['_checkpoint_id'])
            finally:
                with self._turn_lock:self._active_contexts.discard(token)

    def get_chat_recovery(self, run_id: str = '') -> dict:
        try:
            meta,_=config.resolve_context(config.load_config());recovery=None
            if run_id:
                journal=Journal(recovery_location(meta,run_id,'turn'));data=journal.load()
                if data['state']!='running':journal.reconcile(meta)
                # Se a resposta foi gravada antes do fecho abrupto, não gera outra.
                for item in reversed(_load_conversation(meta)):
                    if item.get('role')=='assistant' and item.get('turn_id')==run_id and item.get('turn_state')=='completed' and not journal.unknown():journal.finish('completed');break
                recovery=journal.describe()
            return _ok(runs=list_turn_recovery(meta),recovery=recovery)
        except Exception as exc:return _err(str(exc))

    def resolve_chat_recovery(self, run_id: str, action_id: str, outcome: str, note: str) -> dict:
        try:
            cfg=config.load_config();meta,_=config.resolve_context(cfg)
            if self._agent_context(cfg).get('readonly'):raise ValueError('Seleciona Implementar para confirmar operações anteriores.')
            return _ok(recovery=Journal(recovery_location(meta,run_id,'turn')).resolve(action_id,outcome,note))
        except Exception as exc:return _err(str(exc))

    def resume_chat_turn(self, run_id: str, instruction: str = '', use_current_model: bool = False) -> dict:
        try:
            import copy
            cfg=config.load_config();meta,output=config.resolve_context(cfg);journal=Journal(recovery_location(meta,run_id,'turn'));self.get_chat_recovery(run_id);data=journal.load()
            if data['state'] not in RESUMABLE:raise ValueError('Este pedido não está disponível para retoma.')
            if not isinstance(instruction,str) or len(instruction)>12000:raise ValueError('Instrução de retoma inválida.')
            if str(Path(output).resolve())!=data['workspace']:raise ValueError('O workspace deste pedido mudou; não foi retomado.')
            ctx=self._agent_context(cfg)
            if ctx.get('readonly') and data.get('profile')=='build':raise ValueError('Seleciona Implementar para retomar este pedido.')
            provider,model=self._recovery_model(cfg,data,use_current_model)
            if not provider or not model:raise ValueError('Seleciona um modelo de chat.')
            cfg=copy.deepcopy(cfg);profile=data.get('profile','build');cfg['preferences']['agent_profile']=profile;cfg['preferences'].setdefault('agent_models',{})[profile]=dict(provider_id=provider['id'],model_id=model['id'])
            journal.reconcile(meta);Checkpoints(meta).recover_abandoned();self._auto_compact(meta,cfg)
            conv=_load_conversation(meta);text='Retomar o pedido anterior: '+data['prompt']+('\nOrientação adicional: '+instruction if instruction else '')
            original=next((m for m in conv if m.get('role')=='user' and m.get('turn_id')==run_id),{})
            conv.append(dict(role='user',text=text,media=copy.deepcopy(original.get('media') or data.get('input_media',[])),files=copy.deepcopy(original.get('files') or data.get('input_files',[])),created_at=_now(),recovery_of=run_id))
            self._interjections.clear();self._chat_active=True  # a retoma também aceita mensagens a meio
            try:result=self._run_chat_turn(cfg,conv,meta,output,text,run_id,instruction)
            finally:self._chat_active=False
            unread=self._take_interjections()
            if unread and isinstance(result,dict):result['unread']=unread
            return result
        except Exception as exc:return _err(str(exc))

    def regenerate(self) -> dict:
        try:
            cfg = config.load_config()
            if self._ensure_context(cfg):
                config.save_config(cfg)
            meta_dir, output_dir = config.resolve_context(cfg)
            conv = _load_conversation(meta_dir)
            last_user = next(
                (index for index in range(len(conv) - 1, -1, -1) if conv[index].get("role") == "user"),
                None,
            )
            if last_user is None:
                return _err("Não há uma mensagem do utilizador para regenerar.")
            user_text = conv[last_user].get("text", "") or ""
            _save_conversation(conv[: last_user + 1], meta_dir)
            return self._run_chat_turn(cfg, conv[:last_user + 1], meta_dir, output_dir, user_text)
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def edit_resend(self, index, text: str) -> dict:
        try:
            cfg = config.load_config()
            if self._ensure_context(cfg):
                config.save_config(cfg)
            meta_dir, output_dir = config.resolve_context(cfg)
            conv = _load_conversation(meta_dir)
            try:
                index = int(index)
            except (TypeError, ValueError):
                return _err("Mensagem inválida.")
            if not 0 <= index < len(conv):
                return _err("Mensagem não encontrada.")
            message = conv[index]
            if message.get("role") != "user":
                return _err("Só é possível editar mensagens do utilizador.")
            text = (text or "").strip()
            if not text and not message.get("files") and not message.get("media"):
                return _err("A mensagem não pode ficar vazia.")
            message["text"] = text
            conv = conv[: index + 1]
            _save_conversation(conv, meta_dir)
            return self._run_chat_turn(cfg, conv, meta_dir, output_dir, text)
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def branch_conversation(self, index) -> dict:
        try:
            cfg = config.load_config()
            if self._ensure_context(cfg):
                config.save_config(cfg)
            meta_dir, _output = config.resolve_context(cfg)
            conv = _load_conversation(meta_dir)
            try:
                index = int(index)
            except (TypeError, ValueError):
                return _err("Mensagem inválida.")
            if not 0 <= index < len(conv):
                return _err("Mensagem não encontrada.")
            self._new_conv_entry(cfg, "Ramo")
            config.save_config(cfg)
            new_meta, _out = config.resolve_context(cfg)
            _save_conversation(conv[: index + 1], new_meta)
            return self.get_state()
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))
    def _help_takeover(self, provider, model, problem, automatic, steps, agent_ctx):
        """O pedido vai passar para o modelo de ajuda? Pede a aprovação (sai do PC e gasta créditos) e regista o passo."""
        label = (model.get('name') or model['id']) + ' · ' + (provider.get('name') or provider['id'])
        why = 'O modelo entrou em repetição' if automatic else 'O modelo pediu ajuda'
        detail = (why + '. A partir daqui a conversa, o resultado das ferramentas e os ficheiros que o modelo de ajuda abrir são enviados ao '
                  'provedor externo, e o resto deste pedido gasta créditos dele.' + ('\nBloqueio: ' + problem[:1500] if problem else ''))
        if not self._approve('help', 'Passar o pedido a ' + label, detail, agent_ctx):
            steps.append(dict(kind='tool', title=help_model.HELP_TOOL, body='Passagem do pedido a «' + label + '» recusada pelo utilizador; nada foi enviado.', ok=False))
            return False
        steps.append(dict(kind='tool', title=help_model.HELP_TOOL, ok=True, body=(why + ': o pedido passou para o modelo de ajuda «' + label + '», que continua o trabalho '
                          'com as ferramentas e os ficheiros do projecto até ao fim deste pedido.' + ('\nBloqueio: ' + problem if problem else ''))[:6000]))
        return True

    def _ask_help_model(self, provider, model, args, count, steps, agent_ctx, output_dir, request='', maximum=help_model.MAX_CALLS):
        """Pedido de apoio ao modelo de ajuda. Devolve (texto para o modelo da conversa, consumo de tokens)."""
        label = (model.get('name') or model['id']) + ' · ' + (provider.get('name') or provider['id'])
        question = str(args.get('pergunta') or '').strip()
        files = args.get('ficheiros') or []
        if isinstance(files, str):files = [files]
        asked = ('Pergunta: ' + question + ('\nFicheiros pedidos: ' + ', '.join(str(f) for f in files) if files else ''))[:1500]
        def step(body, ok):steps.append(dict(kind='tool', title=help_model.HELP_TOOL, body=body[:6000], ok=ok))
        order = str(count) + (' de ' + str(maximum) if maximum else '')
        if maximum and count > maximum:
            step('Limite de ' + str(maximum) + ' pedidos de ajuda por pedido atingido; nada foi enviado.', False)
            return 'Limite de pedidos de ajuda deste pedido atingido. Continua com o que já sabes ou explica ao utilizador o que te impede de avançar.', {}
        # Sai do PC para um provedor externo e gasta créditos: passa pela aprovação (em modo automático segue sem perguntar).
        if not self._approve('help', 'Pedir ajuda a ' + label, 'O que vai ser enviado para o provedor externo:\n' + asked, agent_ctx):
            step('Pedido de ajuda a «' + label + '» recusado pelo utilizador; nada foi enviado.\n' + asked, False)
            return 'O utilizador recusou o pedido de ajuda. Continua sozinho ou explica o que te impede de avançar.', {}
        context = {**agent_ctx, 'base': str(output_dir)}
        try:
            result = help_model.ask(provider, model, args, lambda path: scoped_path(path, context), self._cancel_chat, request)
        except Exception as exc:  # noqa: BLE001 — sem chave, sem rede, sem créditos: o modelo da conversa continua sozinho
            step('Pedido de ajuda a «' + label + '» falhou: ' + _fmt_exc(exc) + '\n' + asked, False)
            return 'O pedido de ajuda falhou (' + _fmt_exc(exc)[:300] + '). Continua sozinho ou explica ao utilizador o que te impede de avançar.', {}
        notes = ('\nAvisos: ' + '; '.join(result['avisos'])) if result['avisos'] else ''
        sent = ('\nFicheiros enviados: ' + ', '.join(result['enviados'])) if result['enviados'] else '\nFicheiros enviados: nenhum'
        step('Pedido ' + order + ' a «' + label + '».\nPergunta: ' + question[:1200] + sent + notes + '\n\nResposta:\n' + result['texto'], result['ok'])
        if not result['ok']:
            return result['texto'] + notes, result['usage']
        return ('Resposta do modelo de ajuda «' + label + '» (pedido ' + order + '). Aplica-a tu com as tuas ferramentas e confirma o resultado:\n\n'
                + result['texto'] + notes), result['usage']

    def _handle_tool(self, cfg, tc, generated, steps, agent_ctx, meta_dir, output_dir) -> str:
        started = time.monotonic()
        before = len(steps)
        snapshot=None;key=None;journal=agent_ctx.get('_recovery_journal');action=None;action_observed=False
        try:
            name=tc.get('name','')
            agent_ctx['_hook_trigger']=file_digest(json.dumps(tc.get('arguments') or {},sort_keys=True).encode())
            plan=agent_ctx.get('_hook_plan',{})
            if project_hooks.denied(plan,name):
                message='Ferramenta bloqueada por regra do projeto: '+name
                steps.append(dict(kind='rule',title=name,body=message,ok=False));return json.dumps(dict(error=message),ensure_ascii=False)
            if journal:
                if (name not in READ_TOOLS or name=='agente_delegar') and journal.unknown():
                    message='Ação bloqueada: há operações anteriores com resultado por confirmar. Revê a recuperação na interface.'
                    steps.append(dict(kind='error',title=name,body=message,ok=False));return json.dumps({'error':message,'recovery_blocked':True},ensure_ascii=False)
                previous=journal.previous_effect(tc)
                if previous:
                    message='Esta ação já tem um resultado anterior registado e não foi executada novamente na retoma.'
                    steps.append(dict(kind='recovery',title=name,body=message,ok=True))
                    hooks_ok=self._project_hooks('before_tool',name,agent_ctx,meta_dir,steps) and self._project_hooks('after_tool',name,agent_ctx,meta_dir,steps)
                    return json.dumps(dict(already_observed=True,message=message,previous_output=previous.get('output_preview',''),action_id=previous['id'],hook_failed=not hooks_ok),ensure_ascii=False)
            if not self._project_hooks('before_tool',name,agent_ctx,meta_dir,steps):
                return json.dumps(dict(error='Hook anterior à ferramenta falhou; a ferramenta não foi executada.'),ensure_ascii=False)
            if journal:
                action=journal.begin(tc,name not in READ_TOOLS or name=='agente_delegar');agent_ctx['_recovery_action']=action
            if not agent_ctx.get('readonly') and (name=='executar_comando' or name=='ferramentas_executar' or name.startswith('mcp_') or name in (agent_ctx.get('_direct_ops') or {})):
                snapshot=WorkspaceSnapshot(meta_dir,agent_ctx.get('_guidance_root') or output_dir,name)
                try:key=snapshot.begin()
                except Exception as exc:
                    result=json.dumps({'error':'Não foi possível iniciar o snapshot: '+str(exc)},ensure_ascii=False)
                    if action:journal.returned(action,result)
                    return result
            result=self._handle_tool_inner(cfg, tc, generated, steps, agent_ctx, meta_dir, output_dir)
            if action:journal.returned(action,result);action_observed=True
            if key:
                self._finish_tool_snapshot(snapshot,key,agent_ctx,journal,meta_dir,steps);key=None
            if not self._project_hooks('after_tool',name,agent_ctx,meta_dir,steps):
                return json.dumps(dict(tool_output=result,hook_failed=True,message='A ferramenta devolveu o resultado acima; o hook posterior falhou. Não repitas a ação por esse motivo.'),ensure_ascii=False)
            return result
        except Exception as exc:
            if action and not action_observed:journal.failed(action,str(exc))
            raise
        finally:
            agent_ctx.pop('_recovery_action',None)
            agent_ctx.pop('_hook_trigger',None)
            if key:
                self._finish_tool_snapshot(snapshot,key,agent_ctx,journal,meta_dir,steps)
            if len(steps) > before:
                steps[-1].setdefault("duration_ms", int((time.monotonic() - started) * 1000))

    def _finish_tool_snapshot(self,snapshot,key,ctx,journal,meta,steps):
        try:
            report=snapshot.finish(key)
            changed=Checkpoints(meta).load(key)['files'] if report.get('file_count') else []
            for f in changed:   # 0.7.66: ficheiros que já existiam e um comando alterou (o primeiro original é o que conta)
                if f.get('before'):ctx.setdefault('_side_effects',{}).setdefault(f['path'],(key,f['before']))
            if any(project_validation.is_code_change(f['path']) for f in changed):
                ctx['_workspace_changed']=True
                if journal:journal.code_changed()
            # a lista de ficheiros saltados pode ter milhares de linhas: na conversa fica a contagem e uma amostra
            skipped=report.get('skipped') or []
            if len(skipped)>40:report=dict(report,skipped=skipped[:40],skipped_count=len(skipped))
            steps.append(dict(kind='checkpoint',title='Checkpoint externo',body=json.dumps(report,ensure_ascii=False)[:8000],ok=True,checkpoint_id=key))
        except Exception as exc:steps.append(dict(kind='error',title='Snapshot incompleto',body=str(exc),ok=False))

    def _handle_tool_inner(self, cfg, tc, generated, steps, agent_ctx, meta_dir, output_dir) -> str:
        name = tc.get("name", "")
        if agent_ctx.get('subagent') and name not in (BUILD_CHILD_TOOLS if agent_ctx.get('isolated_build') else CHILD_TOOLS):
            return json.dumps({'error':'Ferramenta bloqueada no subagente.'},ensure_ascii=False)
        if agent_ctx.get('readonly') and name not in (CHILD_TOOLS if agent_ctx.get('subagent') else READ_TOOLS):
            message='Ferramenta bloqueada: este agente só pode ler e analisar.'
            steps.append(dict(kind='error',title=name,body=message,ok=False))
            return json.dumps({'error':message},ensure_ascii=False)
        if name in AGENT_TOOLS:
            return self._dispatch_agent_service(name,tc.get('arguments') or {},cfg,agent_ctx,meta_dir,steps)
        if name=='codigo_semantico':return self._semantic_tool(tc.get('arguments') or {},agent_ctx,meta_dir,steps)
        if name=='tarefas_definir':return self._tasks_tool(tc.get('arguments') or {},meta_dir,steps)
        if name==work_proof.TOOL:return self._proof_tool(tc.get('arguments') or {},agent_ctx,steps)
        if name=='ferramenta_instalar':return self._tool_install_tool(tc.get('arguments') or {},steps)
        if name in ('indice_actualizar','codigo_contexto','codigo_simbolos','contexto_consultar','contexto_registar'):
            try:
                args=tc.get('arguments') or {};root=agent_ctx.get('_guidance_root') or agent_ctx['base'];index=CodeIndex(meta_dir,root)
                if name=='indice_actualizar':result=index.refresh()
                elif name=='contexto_consultar':result=Continuity(meta_dir).load()
                elif name=='contexto_registar':result=Continuity(meta_dir).update(args.get('tipo',''),args.get('texto',''),args.get('id',''),args.get('estado','open'));self._push_tasks(result['tasks'])
                else:
                    index.refresh();result=index.search(args.get('pesquisa',''),min(30,max(1,int(args.get('limite',8)))),name=='codigo_simbolos')
                steps.append(dict(kind='read' if name!='contexto_registar' else 'memory',title=name,body=json.dumps(result,ensure_ascii=False)[:2000],ok=True))
                return json.dumps(result,ensure_ascii=False)
            except Exception as exc:return json.dumps({'error':str(exc)},ensure_ascii=False)
        if name in ('projeto_verificacoes','projeto_validar','projeto_preparar'):
            try:
                root=agent_ctx.get('_guidance_root') or agent_ctx['base'];args=tc.get('arguments') or {}
                if name=='projeto_verificacoes':result=project_validation.discover(root)
                else:result=self._run_validation(cfg,agent_ctx,meta_dir,args.get('ids'),name=='projeto_preparar',agent_ctx.get('_cancel_event') or self._cancel_chat)
                steps.append(dict(kind='validation',title=name,body=json.dumps(result,ensure_ascii=False)[:12000],ok=result.get('state','passed') in ('passed','no_checks')))
                return json.dumps(result,ensure_ascii=False)
            except Exception as exc:return json.dumps({'error':str(exc)},ensure_ascii=False)
        if name in ('browser_ver','ver_imagem','ver_janela') and str((tc.get('arguments') or {}).get('pergunta') or '').strip():
            agent_ctx['_look_question']=str(tc['arguments']['pergunta']).strip()[:400]
        if name=='falha_registar':
            args=tc.get('arguments') or {}
            try:
                result=work_reports.record(agent_ctx.get('_report_target'),args.get('tarefa'),args.get('falha'),args.get('correcao'),agent_ctx.get('_model_id'))
                steps.append(dict(kind='memory',title='falha e correção registadas na rig',body=('%s — FALHA: %s — CORREÇÃO: %s' % tuple(result['registado'].values()))[:900],ok=True))
                return json.dumps(result,ensure_ascii=False)
            except ValueError as exc:
                steps.append(dict(kind='memory',title='falha_registar',body=str(exc),ok=False));return 'Erro em falha_registar: %s' % exc
        if name==project_memory.TOOL:
            args=tc.get('arguments') or {}
            if not project_memory_on(agent_ctx):return 'Erro em nota_guardar: só existe com um projeto aberto e o agente a escrever.'
            try:
                result=project_memory.save(agent_ctx['_project'],args.get('nome'),args.get('descricao'),args.get('texto'))
                steps.append(dict(kind='memory',title='nota apagada' if 'apagada' in result else 'nota guardada',body=('%s — %s' % (result['nota'],str(args.get('descricao') or '')))[:400],ok=True));return json.dumps(result,ensure_ascii=False)
            except (ValueError,OSError) as exc:
                steps.append(dict(kind='memory',title='nota_guardar',body=str(exc),ok=False));return 'Erro em nota_guardar: %s' % exc
        if name=='licao_guardar':
            import lessons
            try:
                result=lessons.add((tc.get('arguments') or {}).get('situacao'),(tc.get('arguments') or {}).get('licao'))
                steps.append(dict(kind='memory',title='lição guardada',body=str((tc.get('arguments') or {}).get('licao'))[:400],ok=True));return json.dumps(result,ensure_ascii=False)
            except (ValueError,OSError) as exc:
                steps.append(dict(kind='memory',title='licao_guardar',body=str(exc),ok=False));return 'Erro em licao_guardar: %s' % exc
        if name in ('sprites_cortar','sprites_juntar'):
            if not agent_ctx.get('on'):return 'Erro em %s: Modo agente desativado.' % name
            if agent_ctx.get('readonly'):return 'Erro em %s: Este agente só pode ler e analisar.' % name
            return self._agent_sprites(name,tc.get('arguments') or {},agent_ctx,steps)
        if name in ('assets_catalogar','assets_procurar'):
            return self._agent_assets(name,tc.get('arguments') or {},agent_ctx,steps,meta_dir)
        if name=='ciber_consultar':
            import cyber_tools
            if not agent_ctx.get('on'):return 'Erro em ciber_consultar: Modo agente desativado.'
            asked=str((tc.get('arguments') or {}).get('procurar') or '')
            try:result,ok=cyber_tools.consult(asked),True
            except (ValueError,OSError) as exc:result,ok='Erro em ciber_consultar: %s' % exc,False
            steps.append(dict(kind='read',title='cibersegurança: '+asked[:80],body=result[:1500],ok=ok));return result
        if name=='rede_verificar':
            import network_check
            args=tc.get('arguments') or {}
            if not agent_ctx.get('on'):return 'Erro em rede_verificar: Modo agente desativado.'
            if agent_ctx.get('readonly'):return 'Erro em rede_verificar: Este agente só pode ler e analisar; a verificação de rede pede-se na conversa principal.'
            asked=str(args.get('alvo') or '')
            try:
                hosts,label=network_check.targets(asked);wanted=network_check.ports(args.get('portas'),single=len(hosts)==1)
                # confirma-se sempre, mesmo em modo automático: é a app a ligar-se a outras máquinas da rede
                detail='Alvo: %s\nPortas TCP: %d (%s)\nSó leitura: liga-se a cada porta e lê o que o serviço diz; não tenta palavras-passe.' % (label,len(wanted),str(args.get('portas') or 'comuns')[:80])
                if not self._approve('network','Verificar portas abertas na rede',detail,{**agent_ctx,'approval':'each'}):
                    steps.append(dict(kind='tool',title='verificação de rede: '+label[:80],body='Recusada pelo utilizador.',ok=False));return 'Erro em rede_verificar: o utilizador recusou esta verificação. Não insistas; pergunta-lhe o que prefere.'
                result,ok=network_check.check(asked,args.get('portas'),self._cancel_chat.is_set),True
            except (ValueError,OSError) as exc:result,ok,label='Erro em rede_verificar: %s' % exc,False,asked
            steps.append(dict(kind='tool',title='verificação de rede: '+label[:80],body=result[:3000],ok=ok));return result
        if name in ('binario_ver','binario_alterar','binario_anotar'):
            if not agent_ctx.get('on'):return 'Erro em %s: Modo agente desativado.' % name
            if agent_ctx.get('readonly') and name!='binario_ver':return 'Erro em %s: Este agente só pode ler e analisar.' % name
            return self._agent_binary(name,tc.get('arguments') or {},agent_ctx,steps,meta_dir)
        if name=='ver_janela':
            return self._view_window(tc.get('arguments') or {},agent_ctx,meta_dir,steps)
        if name in ('processo_iniciar','processos_listar','processo_resultado','processo_cancelar'):
            try:
                args=tc.get('arguments') or {}
                if not agent_ctx.get('on'):raise ValueError('Modo agente desativado.')
                if name=='processo_iniciar':result=self._start_command(cfg,agent_ctx,meta_dir,args.get('comando',''),args.get('cwd',''),args.get('timeout',3600))
                elif name=='processos_listar':result=dict(jobs=list_commands(meta_dir))
                elif name=='processo_cancelar':result=self._commands.cancel(meta_dir,args.get('id',''))
                else:result=load_command(meta_dir,args.get('id',''))
                steps.append(dict(kind='cmd',title=name,body=json.dumps(result,ensure_ascii=False)[:2000],ok=True))
                return json.dumps(result,ensure_ascii=False)
            except Exception as exc:return json.dumps({'error':str(exc)},ensure_ascii=False)
        if name in (agent_ctx.get('_direct_ops') or {}):   # operação de uma ferramenta local posta diretamente na lista
            try:
                def approve(server,tool_name,arguments):
                    return self._approve("folder:"+server["id"],server["name"]+" / "+tool_name,json.dumps(arguments,ensure_ascii=False)[:10000],{**agent_ctx,"approval":"each"})
                result=self._folder_tools.execute(config.load_config(),agent_ctx['_direct_ops'][name],name,tc.get("arguments") or {},approve)
                result=self._capture_mcp_images(result,generated,meta_dir,output_dir)
                text=json.dumps(result,ensure_ascii=False)
                if len(text)>120000:text=json.dumps({"truncated":True,"text":text[:110000]},ensure_ascii=False)
                steps.append({"kind":"mcp","title":name,"body":text[:2000],"ok":not result.get("isError",False)})
                return text
            except Exception as exc:
                steps.append({"kind":"mcp","title":name,"body":str(exc),"ok":False})
                return json.dumps({"error":str(exc)},ensure_ascii=False)
        if name in ("ferramentas_listar","ferramentas_pesquisar","ferramentas_executar"):
            try:
                args=tc.get("arguments") or {}
                current=config.load_config()
                def approve(server,tool_name,arguments):
                    return self._approve("folder:"+server["id"],server["name"]+" / "+tool_name,json.dumps(arguments,ensure_ascii=False)[:10000],{**agent_ctx,"approval":"each"})
                if name=="ferramentas_listar":
                    result={"tools":[{k:r.get(k) for k in ("id","name","description","enabled","error","scope")} for r in self._folder_tools.status(current)]}
                elif name=="ferramentas_pesquisar":
                    result=self._folder_tools.search(current,args.get("id",""),args.get("pesquisa",""))
                else:result=self._folder_tools.execute(current,args.get("id",""),args.get("operacao",""),args.get("argumentos",{}),approve)
                result=self._capture_mcp_images(result,generated,meta_dir,output_dir)
                text=json.dumps(result,ensure_ascii=False)
                if len(text)>120000:text=json.dumps({"truncated":True,"text":text[:110000]},ensure_ascii=False)
                steps.append({"kind":"mcp","title":name,"body":text[:2000],"ok":not result.get("isError",False)})
                return text
            except Exception as exc:
                steps.append({"kind":"mcp","title":name,"body":str(exc),"ok":False})
                return json.dumps({"error":str(exc)},ensure_ascii=False)
        if name.startswith("mcp_"):
            try:
                def approve(server, tool_name, arguments):
                    return self._approve("mcp:"+server["id"], "MCP / "+server["name"]+" / "+tool_name, json.dumps(arguments,ensure_ascii=False)[:10000], {**agent_ctx,"approval":"each"})
                result=self._mcp.call(name,tc.get("arguments",{}) or {},cfg.get("mcp_servers",[]),approve)
                result=self._capture_mcp_images(result,generated,meta_dir,output_dir)
                text=json.dumps(result,ensure_ascii=False)
                if len(text)>30000:text=json.dumps({"truncated":True,"text":text[:28000]},ensure_ascii=False)
                steps.append({"kind":"mcp","title":name,"body":text[:2000],"ok":not result.get("isError",False)})
                return text
            except Exception as exc:
                steps.append({"kind":"mcp","title":name,"body":str(exc),"ok":False})
                return json.dumps({"error":str(exc)},ensure_ascii=False)
        if name in BROWSER_TOOLS:
            return self._dispatch_browser_tool(name, tc.get("arguments", {}) or {}, steps, agent_ctx)
        if name in LOCAL_TOOLS or name in RIG_TOOLS:
            return self._dispatch_local_tool(name, tc.get("arguments", {}) or {}, steps, agent_ctx, meta_dir, output_dir)
        if name == knowledge.TOOL:
            args = tc.get('arguments') or {}
            try:
                if not agent_ctx.get('on'):
                    raise ValueError('Modo agente desativado.')
                result, ok = knowledge.consult(cfg, args.get('procurar'), args.get('area')), True
            except ValueError as exc:
                result, ok = 'Erro em %s: %s' % (name, exc), False
            steps.append(dict(kind='tool', title=name, body=('«%s»\n' % args.get('procurar') + result)[:2000], ok=ok))
            return result
        if name == 'peca_openscad':
            return self._build_scad(cfg, tc.get('arguments') or {}, generated, steps, agent_ctx, meta_dir, output_dir)
        if name in CODING_TOOLS:
            return self._dispatch_coding_tool(name,tc.get('arguments') or {},agent_ctx,steps)
        if name in _AGENT_TOOL_NAMES:
            return self._dispatch_agent_tool(name, tc.get("arguments", {}) or {}, agent_ctx, steps)
        return 'Ferramenta desconhecida: %s' % name

    def _capture_mcp_images(self,result,generated,meta_dir,output_dir):
        """Binary stays on disk and in multimodal messages, never tool logs."""
        clean=dict(result);content=[];count=0
        for part in result.get('content',[]):
            if part.get('type')!='image':content.append(part);continue
            try:
                mime=part.get('mimeType');encoded=part.get('data','')
                if count>=4 or not isinstance(encoded,str) or len(encoded)>2800000:raise ValueError('Imagem excede o limite de pré-visualização.')
                data=base64.b64decode(encoded,validate=True)
                valid=(mime=='image/png' and data.startswith(b'\x89PNG\r\n\x1a\n')) or (mime=='image/jpeg' and data.startswith(b'\xff\xd8\xff')) or (mime=='image/webp' and data.startswith(b'RIFF') and data[8:12]==b'WEBP')
                if not valid:raise ValueError('Formato de pré-visualização inválido.')
                ext={'image/png':'png','image/jpeg':'jpg','image/webp':'webp'}[mime]
                entry=storage.save_media([data],{'prompt':'Pré-visualização MCP','provider_name':'MCP'},str(output_dir),meta_dir,ext=ext)[0]
                entry['mcp_preview']=True;generated.append(entry);count+=1
                content.append({'type':'text','text':'Pré-visualização guardada: '+entry['path']})
            except (ValueError,TypeError) as exc:content.append({'type':'text','text':str(exc)})
        clean['content']=content
        return clean

    def _agent_assets(self, name, args, agent_ctx, steps, meta_dir) -> str:
        """Catálogo de assets do projecto: medir e descrever (assets_catalogar) e procurar (assets_procurar)."""
        import asset_catalog
        import project_images
        import project_library
        try:
            if not agent_ctx.get('on'):
                raise ValueError('Modo agente desativado.')
            root = Path(agent_ctx.get('_guidance_root') or agent_ctx['base'])
            catalog = asset_catalog.Catalog(meta_dir, root)
            folder = str(args.get('pasta') or '.').strip() or '.'
            if name == 'assets_procurar':
                counts = catalog.counts()
                if not counts['total']:
                    return 'Ainda não há catálogo de assets neste projecto. Chama primeiro assets_catalogar.'
                rows = catalog.search(str(args.get('texto') or ''), str(args.get('tipo') or ''), '' if folder == '.' else folder, args.get('limite') or 40)
                steps.append(dict(kind='read', title='🎨 assets_procurar', body='%d resultado(s) para «%s»' % (len(rows), str(args.get('texto') or '')[:80]), ok=True))
                if not rows:
                    return 'Nada no catálogo com essas palavras (%d ficheiros catalogados, %d imagens descritas). Tenta outras palavras ou lista tudo sem «texto».' % (counts['total'], counts['descritas'])
                return '\n'.join(rows) + '\n\n[As medidas são do ficheiro; a grelha «palpite» pode estar errada e as descrições são de um modelo. Confirma com ver_imagem o que for decisivo.]'
            report = catalog.refresh(folder)
            described = failed = 0
            note = ''
            pending = catalog.pending(folder)
            adapter, provider, reader = agent_ctx.get('_describer') or (None, None, None)
            if args.get('descrever') is False:
                note = 'Descrições não pedidas.'
            elif pending and reader is None:
                note = 'Sem descrições: nem o modelo em uso nem outro do mesmo provedor leem imagens.'
            elif pending:
                limit = max(1, min(int(args.get('maximo') or 15), 40))
                started = time.monotonic()
                cancel = agent_ctx.get('_cancel_event') or self._cancel_chat
                for relative in pending[:limit]:
                    if cancel.is_set() or time.monotonic() - started > 240:   # cada descrição é um pedido ao modelo: há um teto de tempo por chamada
                        break
                    if project_library.is_secret(root / relative):
                        continue
                    self._stream_js("window.setStatusMessage && window.setStatusMessage('🎨 A descrever assets… %d/%d')" % (described + failed + 1, min(limit, len(pending))))
                    try:
                        shown = project_images.load(root / relative)
                        entry = catalog.load()['ficheiros'].get(relative, {})
                        known = asset_catalog.line(relative, entry)
                        message = [dict(role='user', content=[dict(type='text', text=asset_catalog.DESCRIBE + '\nO que já se mediu: ' + known),
                                                               dict(type='image_url', image_url=dict(url='data:%s;base64,%s' % (shown['mime'], base64.b64encode(shown['data']).decode())))])]
                        text = (adapter(provider, reader, message, [], {}).get('content') or '').strip()
                        if not text:
                            raise ValueError('sem resposta')
                        catalog.describe(relative, text)
                        described += 1
                    except Exception as exc:  # noqa: BLE001  (uma imagem que falha não pára as outras)
                        failed += 1
                        note = 'Última falha ao descrever (%s): %s' % (relative, str(exc)[:160])
                        if failed >= 3 and not described:
                            break   # o modelo de visão não está a responder: não vale a pena insistir nesta chamada
            left = len(catalog.pending(folder))
            counts = catalog.counts()
            text = ('Catálogo de assets atualizado: %d ficheiros (%d imagens, %d sons, %d fontes); %d novos, %d alterados, %d retirados. '
                    'Imagens descritas agora: %d; por descrever: %d.' % (counts['total'], counts['imagens'], counts['sons'], counts['fontes'], report['novos'], report['mudados'], report['retirados'], described, left))
            if report.get('cheio'):
                text += ' O catálogo parou nos %d ficheiros: cataloga por pastas.' % asset_catalog.MAX_FILES
            if note:
                text += ' ' + note
            if left and described:
                text += ' Chama assets_catalogar outra vez para descrever as que faltam, ou segue já com assets_procurar.'
            steps.append(dict(kind='read', title='🎨 assets_catalogar', body=text[:600], ok=True))
            return text + ' Usa assets_procurar para consultar.'
        except Exception as exc:  # noqa: BLE001
            steps.append(dict(kind='read', title='🎨 ' + name, body=str(exc)[:400], ok=False))
            return 'Erro em %s: %s' % (name, exc)

    def _borrowed_look(self, chat_adapter, provider, reader, message, steps, question="") -> dict:
        """«Olhos emprestados»: o modelo de visão do provedor descreve a imagem ao modelo de conversa, que só lê texto."""
        self._stream_js("window.setStatusMessage && window.setStatusMessage('🖼️ A ler a imagem…')")
        described = browser_view.borrowed(chat_adapter, provider, reader, message, question)
        ok = described.pop("_ok")
        steps.append(dict(kind="tool", title="leitura da imagem", ok=ok, body=("A imagem foi descrita pelo modelo de visão (%s); o modelo em uso só lê texto." % (reader.get("name") or reader.get("id") or "visão"))
                          if ok else described["content"][:400]))
        return described

    def _view_window(self, args, agent_ctx, meta_dir, steps) -> str:
        """Mostra ao modelo a janela de um programa lançado com processo_iniciar. Só ver; só janelas de processos
        descendentes dos que a app lançou neste projecto."""
        import project_images
        import window_view
        try:
            if not agent_ctx.get("on"):
                raise ValueError("Modo agente desativado.")
            if not browser_view.can_see(agent_ctx):
                raise ValueError("O modelo em uso não lê imagens, por isso não pode ver a janela. O utilizador tem de escolher um modelo que leia imagens.")
            wanted = str(args.get("id") or "").strip()
            jobs = [load_command(meta_dir, wanted)] if wanted else [job for job in list_commands(meta_dir) if job.get("state") == "running"]
            pids = [job["pid"] for job in jobs if job.get("pid") and job.get("state") == "running"]
            if not pids:
                raise ValueError("Esse processo já não está a correr." if wanted else "Não há nenhum processo teu a correr. Lança o programa com processo_iniciar e espera que a janela abra.")
            rows = window_view.windows(window_view.family(pids))
            if not rows:
                raise ValueError("O programa está a correr mas ainda não tem nenhuma janela visível. Espera uns segundos e tenta outra vez; vê também processo_resultado, pode ter dado erro ao arrancar.")
            pick = str(args.get("janela") or "").strip().lower()
            chosen = next((row for row in rows if pick in row["title"].lower()), None) if pick else rows[0]
            if chosen is None:
                raise ValueError("Nenhuma janela com esse título. Janelas abertas: " + "; ".join("«%s»" % row["title"] for row in rows[:8]))
            shown = project_images.shape(window_view.grab(chosen["hwnd"]))
            name = "janela «%s»" % (chosen["title"] or "sem título")
            agent_ctx.setdefault("_seen_images", []).append((shown, name, ""))
            others = [row["title"] for row in rows if row is not chosen]
            text = ("A %s segue como imagem na mensagem a seguir a este resultado (%d×%d píxeis). " % (name, shown["original"][0], shown["original"][1]) +
                    ("O programa tem mais janelas: " + "; ".join("«%s»" % title for title in others[:6]) + ". " if others else "") + "Só a podes ver; não há rato nem teclado nesta janela.")
            steps.append(dict(kind="read", title="🪟 " + name, body="%d×%d píxeis" % tuple(shown["original"]), ok=True))
            return text
        except Exception as exc:  # noqa: BLE001
            steps.append(dict(kind="read", title="🪟 ver_janela", body=str(exc), ok=False))
            return "Erro em ver_janela: " + str(exc)

    @staticmethod
    def _is_rig_admin(url) -> bool:
        """A página de administração da rig tem a sessão de administrador aberta: o agente não corre código lá."""
        try:
            import rig
            from urllib.parse import urlsplit
            lan = ((rig.find(config.load_config()) or {}).get("rig_lan") or "").strip()
            if not lan:
                return False
            page, home = urlsplit(url), urlsplit(lan if "://" in lan else "http://" + lan)
            return page.netloc.lower() == home.netloc.lower() and page.path.rstrip("/").startswith("/admin")
        except Exception:  # noqa: BLE001
            return False

    def _dispatch_browser_tool(self, name, args, steps, agent_ctx=None):
        try:
            if self._window is None or sys.platform != "win32":
                raise RuntimeError("O browser integrado não está disponível nesta sessão.")
            opened = self.open_browser(args.get("url", "") if name == "browser_abrir" else "")
            if not opened.get("ok"):
                raise RuntimeError(opened.get("error"))
            self._window.evaluate_js("window.showBrowserForAgent(); true")
            button = {"esquerdo": "left", "direito": "right", "meio": "middle"}.get(args.get("botao") or "esquerdo")
            if not button:
                raise ValueError("Botão inválido: usa esquerdo, direito ou meio.")
            double = args.get("duplo") is True
            wheel = name == "browser_deslocar" and args.get("x") is not None and args.get("y") is not None
            if name in ("browser_ver", "browser_clicar_ponto") or wheel:
                # Ver a página como imagem e clicar por coordenadas (jogos em canvas): a captura segue numa mensagem à parte.
                if not browser_view.can_see(agent_ctx):
                    raise RuntimeError(browser_view.NO_VISION)
                grid = args.get("grelha", True) is not False
                if name == "browser_clicar_ponto":
                    self._browser.click_point(args.get("x"), args.get("y"), args.get("x2"), args.get("y2"), button=button, double=double)
                elif wheel:
                    self._browser.wheel(args.get("x"), args.get("y"), args.get("pixels", 600), args.get("horizontal", 0))
                zone = [args.get(key) for key in ("x", "y", "largura", "altura")] if name == "browser_ver" and args.get("largura") is not None else None
                if zone is not None and None in zone:
                    raise ValueError("Para ampliar uma zona indica x, y, largura e altura (em píxeis da última captura).")
                shot = self._browser.capture(grid=grid, zone=zone) if zone is not None else self._browser.capture(grid=grid)
                if agent_ctx is not None:
                    agent_ctx.setdefault('_browser_shots', []).append(shot)
                done = (("Arrastado de (%s, %s) a (%s, %s). " % (args.get("x"), args.get("y"), args.get("x2"), args.get("y2")) if args.get("x2") is not None and args.get("y2") is not None
                         else "%s em (%s, %s). " % ({"left": "Clicado", "right": "Clique direito", "middle": "Clique do meio"}[button] + (" duas vezes" if double else ""), args.get("x"), args.get("y")))
                        if name == "browser_clicar_ponto" else "Roda do rato em (%s, %s): %s píxeis. " % (args.get("x"), args.get("y"), args.get("pixels", 600)) if wheel else "")
                result = {"url": shot["url"], "title": shot["title"], "resultado": browser_view.ZOOMED % (shot["width"], shot["height"], *zone, shot.get("zoom", "")) if zone is not None
                          else done + browser_view.describe(shot, grid)}
            elif name == "browser_executar_js":
                page = self._browser.state()
                if self._is_rig_admin(page.get("url", "")):
                    raise RuntimeError("Não corro código na página de administração da rig: tem a sessão de administrador aberta.")
                result = {"url": page.get("url", ""), "title": page.get("title", ""), "resultado": self._browser.evaluate(args.get("codigo", ""))}
            elif name == "browser_ecra":
                import embedded_browser
                size = args.get("tamanho")
                if size == "normal" or (not size and not args.get("largura")):
                    width, height = self._browser.emulate()
                elif size:
                    if size not in embedded_browser.SCREENS:
                        raise ValueError("Tamanho desconhecido: usa telemovel, tablet, portatil ou normal.")
                    width, height = self._browser.emulate(*embedded_browser.SCREENS[size])
                else:
                    width, height = self._browser.emulate(args.get("largura"), args.get("altura") or 0, int(args.get("largura") or 0) < 700)
                done = "A página está agora com %d×%d píxeis%s. " % (width, height, " (o tamanho do painel)" if size == "normal" or (not size and not args.get("largura")) else "")
                if (agent_ctx or {}).get("_vision", True):
                    shot = self._browser.capture(grid=True)
                    if agent_ctx is not None:
                        agent_ctx.setdefault("_browser_shots", []).append(shot)
                    result = {"url": shot["url"], "title": shot["title"], "resultado": done + browser_view.describe(shot, True)}
                else:
                    result = {**self._browser.read(), "resultado": done}
            elif name == "browser_sequencia":
                if not browser_view.can_see(agent_ctx):
                    raise RuntimeError(browser_view.NO_VISION)
                frames = self._browser.frames(args.get("capturas") or 4, args.get("intervalo") or 0.3)
                shot = browser_view.contact_sheet(frames)
                if agent_ctx is not None:
                    agent_ctx.setdefault("_browser_shots", []).append(shot)
                moments = ", ".join("%.1f" % moment for moment, _shot in frames)
                result = {"url": shot["url"], "title": shot["title"], "resultado": browser_view.SEQUENCE % (len(frames), moments)}
            elif name == "browser_consola":
                rows = self._browser.console(clear=args.get("limpar") is True, only_errors=args.get("so_erros") is True)
                page = self._browser.state()
                result = {"url": page.get("url", ""), "title": page.get("title", ""), "total": len(rows), "mensagens": rows[-60:]}
                if not rows:
                    result["nota"] = "A consola está vazia: a página não escreveu nada nem deu erros desde que carregou."
                elif len(rows) > 60:
                    result["nota"] = "Só as 60 mais recentes."
            elif name == "browser_esperar":
                import time
                until = time.monotonic() + max(0.2, min(30.0, float(args.get("segundos") or 1)))
                while time.monotonic() < until and not self._cancel_chat.is_set():
                    time.sleep(0.1)
                if (agent_ctx or {}).get("_vision", True):
                    shot = self._browser.capture(grid=True)
                    if agent_ctx is not None:
                        agent_ctx.setdefault("_browser_shots", []).append(shot)
                    result = {"url": shot["url"], "title": shot["title"], "resultado": browser_view.describe(shot, True)}
                else:
                    result = self._browser.read()
            elif name == "browser_tecla" and args.get("texto"):
                self._browser.type_text(args.get("texto"), args.get("ref", ""))
                result = self._browser.interact("key", key=args["tecla"]) if args.get("tecla") else self._browser.read()
            elif name == "browser_abas":
                action = args.get("acao")
                if action == "nova":
                    self._browser.new_tab(self._browser_url(args.get("url", "")))
                elif action == "mudar":
                    self._browser.select_tab(args.get("aba", ""))
                elif action == "fechar":
                    self._browser.close_tab(args.get("aba", ""))
                elif action != "listar":
                    raise ValueError("Ação de abas inválida: usa listar, nova, mudar ou fechar.")
                rows = self._browser.tab_list()
                current = next((row for row in rows if row["active"]), {})
                result = {"url": current.get("url", ""), "title": current.get("title", ""), "aba_atual": current.get("id", ""),
                          "abas": [{"id": row["id"], "titulo": row["title"], "url": row["url"], "atual": row["active"]} for row in rows]}
                if action in ("nova", "mudar"):
                    result["nota"] = "As ferramentas do browser trabalham agora nesta aba; lê-a com browser_ler ou browser_ver."
            elif name in ("browser_abrir", "browser_ler"):
                result = self._browser.read()
            elif name == "browser_navegar":
                action = {"voltar":"back","avancar":"forward","recarregar":"reload"}.get(args.get("acao"))
                if not action:
                    raise ValueError("Ação de navegação inválida.")
                self._browser.action(action)
                import time
                time.sleep(0.2)
                result = self._browser.read()
            else:
                action = {"browser_clicar":"click","browser_escrever":"fill","browser_tecla":"key","browser_deslocar":"scroll"}[name]
                result = self._browser.interact(action,ref=args.get("ref", ""),text=args.get("texto", ""),key=args.get("tecla", ""),amount=args.get("pixels",600),button=button,double=double)
            if name != "browser_consola" and isinstance(result, dict):
                try:
                    errors = self._browser.error_count()
                except Exception:  # noqa: BLE001
                    errors = 0
                if errors:
                    result["erros_na_consola"] = "%d erro(s) na consola desta página; vê-os com browser_consola." % errors
            steps.append({"kind":"browser","title":name,"body":result.get("url", "") + "\n" + result.get("title", ""),"ok":True})
            return json.dumps(result,ensure_ascii=False)
        except Exception as exc:
            steps.append({"kind":"browser","title":name,"body":str(exc),"ok":False})
            return json.dumps({"error":str(exc)},ensure_ascii=False)

    def _dispatch_local_tool(self, name, args, steps, agent_ctx, meta_dir, output_dir):
        try:
            context = {**agent_ctx, "base":str(output_dir)}
            if name == "git_consultar":
                result = git_query(args, context)
            elif name == "pesquisar_web":
                import web_search
                rows = web_search.search(args.get("consulta", ""), args.get("resultados") or 6)
                result = {"consulta": args.get("consulta", ""), "resultados": rows}
                if not rows:
                    result["nota"] = "Sem resultados. Tenta outras palavras, ou menos palavras."
            elif name.startswith("sqlite_"):
                path = scoped_path(args.get("caminho", ""), context)
                write = name == "sqlite_executar"
                if write and not self._approve("database", "Alterar base SQLite", str(path)+"\n"+args.get("sql", ""), agent_ctx):
                    raise RuntimeError("Escrita SQLite recusada pelo utilizador.")
                result = sqlite_run(path,args.get("sql", ""),args.get("parametros"),write=write,limit=args.get("limite",100),schema=name=="sqlite_schema")
            elif name.startswith("conhecimento_"):
                store = KnowledgeStore(meta_dir)
                embed = signature = None
                try:  # embeddings só quando a pesquisa por significado está ligada e configurada; senão, FTS
                    embed, signature = self._semantic_embedder(config.load_config())
                except Exception:
                    embed = signature = None
                if name == "conhecimento_guardar":
                    vector = None
                    if embed:
                        try: vector = embed([((args.get("titulo") or "")+"\n"+(args.get("texto") or ""))[:2000]])[0]
                        except Exception: vector = None
                    result = store.save(args.get("titulo"),args.get("texto",""),args.get("etiquetas",""),args.get("tipo",""),args.get("ref",""),args.get("id"),vector=vector,signature=signature or "")
                elif name == "conhecimento_procurar":
                    consulta = args.get("consulta","")
                    qv = None
                    if embed and (consulta or "").strip():
                        try: qv = embed([consulta[:2000]])[0]
                        except Exception: qv = None
                    result = store.search(consulta,args.get("limite",20),query_vector=qv,signature=signature or "")
                elif name == "conhecimento_ler": result = store.read(args.get("id"))
                else: result = store.forget(args.get("id"))
            elif name == "biblioteca_procurar":
                result = self._library().search(args.get("pesquisa", ""), args.get("limite", 8), args.get("projecto", ""))
            elif name == "biblioteca_ler":
                result = self._library().read(args.get("projecto", ""), args.get("caminho", ""), args.get("linha", 1), args.get("limite", 200))
            elif name == "rig_executar":
                result = self._rig_execute(args, agent_ctx)
            elif name == "rig_temp_listar":
                result = self._rig_temp_list()
            elif name == "rig_temp_limpar":
                result = self._rig_temp_clear()
            elif name == "excel_analisar":
                import excel_tool
                provider, model = _resolve_agent_model(config.load_config(), agent_ctx.get("profile", "build"))
                if provider is None or model is None:
                    result = {"ok": False, "erro": "Não há modelo de conversa escolhido para a análise."}
                else:
                    path = scoped_path(args.get("caminho", ""), context)
                    result = excel_tool.analyse(str(path), args.get("pergunta", ""), provider, model,
                                                max_turns=int(args.get("iteracoes", 3) or 3),
                                                validation=args.get("validar", True) is not False)
            else:
                memory = GraphMemory(meta_dir)
                if name == "memoria_guardar": result = memory.save(args.get("nome"),args.get("tipo","facto"),args.get("observacoes",[]))
                elif name == "memoria_relacionar": result = memory.relate(args.get("origem"),args.get("destino"),args.get("relacao"))
                elif name == "memoria_consultar": result = memory.search(args.get("pesquisa", ""))
                else: result = memory.forget(args.get("nome", ""))
            encoded = json.dumps(result,ensure_ascii=False,default=str)
            if len(encoded)>30000:
                encoded=json.dumps({"truncated":True,"text":encoded[:28000]},ensure_ascii=False)
            steps.append({"kind":"tool","title":name,"body":encoded[:2000],"ok":not (isinstance(result,dict) and result.get("ok") is False)})
            return encoded
        except Exception as exc:
            steps.append({"kind":"tool","title":name,"body":str(exc),"ok":False})
            return json.dumps({"error":str(exc)},ensure_ascii=False)

    def _build_scad(self, cfg, args, generated, steps, agent_ctx, meta_dir, output_dir) -> str:
        """``peca_openscad``: a rig compila e mede um ``.scad`` do projecto; o STL fica ao lado e a vista aparece na conversa."""
        import model3d
        try:
            if not agent_ctx.get('on'):
                raise ValueError('Modo agente desativado.')
            where = work_reports.target(cfg)
            if not where:
                raise ValueError('A rig não está ligada.')
            source = scoped_path(str(args.get('ficheiro') or '').strip(), {**agent_ctx, 'base': str(output_dir)})
            if source.suffix.lower() != '.scad' or not source.is_file():
                raise ValueError('Não encontrei esse ficheiro .scad. Escreve-o primeiro e dá o caminho dele.')
            code = source.read_text(encoding='utf-8-sig', errors='replace')
            if not code.strip() or len(code) > model3d.MAX_SCAD:
                raise ValueError('O .scad está vazio ou é grande demais.')
            size = args.get('medidas_mm') or None
            try:
                size = [float(value or 0) for value in size] if size else None
            except (TypeError, ValueError):
                size = [0]
            if size and (len(size) != 3 or not all(0 <= value <= 5000 for value in size)):
                raise ValueError('medidas_mm são três números: [X, Y, Z] em milímetros.')
            try:
                holes = None if args.get('furos') in (None, '') else int(args['furos'])
            except (TypeError, ValueError):
                raise ValueError('furos é um número inteiro.') from None
            target = model3d.built_path(source)
            if not self._approve('write', 'Compilar uma peça na rig', '%s\n→ %s' % (source, target), agent_ctx):
                raise ValueError('Peça recusada pelo utilizador.')
            result, data, preview = model3d.compile_scad(where, code, size, holes)
            if data:
                target.write_bytes(data)
                result['ficheiro'] = str(target)
            if preview:
                entry = storage.save_media([preview], dict(prompt='Vistas de ' + target.name, provider_name='Rig'), str(output_dir), meta_dir, ext='png')[0]
                entry['mcp_preview'] = True   # o modelo que lê imagens confere a forma; o relatório confere as medidas
                generated.append(entry)
            text = json.dumps(result, ensure_ascii=False)
            steps.append(dict(kind='tool', title='peca_openscad', body=result['relatorio'][:2000], ok=result['ok']))
            return text
        except (ValueError, OSError, model3d.Model3dError) as exc:
            steps.append(dict(kind='tool', title='peca_openscad', body=str(exc), ok=False))
            return 'Erro em peca_openscad: %s' % exc
