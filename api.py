"""Classe `Api` exposta ao JavaScript via pywebview (`js_api`).

Conversa com modelos de texto (que também leem imagens, se o modelo souber) + MODO AGENTE.
A geração de imagem, vídeo e áudio saiu na 0.7.97.

Modo agente (opcional, ligado nas Configurações): o modelo de chat pode chamar
ferramentas para mexer em ficheiros e correr comandos, à semelhança do Claude
Code / Codex:
  - listar_pasta, ler_ficheiro, escrever_ficheiro, executar_comando

Segurança do modo agente:
  - Âmbito de ficheiros: "project" (projeto ativo) ou "computer" (todo o PC).
  - Aprovação: "each" (confirma cada ação), "writes" (confirma escrita/comandos
    uma vez por categoria) ou "auto" (sem confirmar). As confirmações aparecem
    como um cartão na app; sem janela/confirmação, a ação é RECUSADA.
  - Escritas diretas em âmbito "project" ficam na pasta; comandos podem usar todo o PC.

Regras mantidas:
  - A chave de API NUNCA é devolvida ao frontend (só `has_key`).
  - Erros são devolvidos como {"ok": False, "error": "..."} — nunca em silêncio.
  - Nada é apagado do disco sem pedido explícito.

Organização: este ficheiro tem só o núcleo (arranque, estado, preferências,
terminal e aprovações). Os restantes métodos da ponte vêm de classes-base,
uma por tema, de que `Api` herda:
  - `api_chat.ChatApi`             pedido, ciclo modelo/ferramentas, retoma
  - `api_agent.AgentApi`           agente, subagentes, propostas, skills
  - `api_code.CodeApi`             checkpoints, patches, ficheiros e comandos
  - `api_operations.OperationsApi` comandos em segundo plano, hooks, validação, Git
  - `api_context.ContextApi`       janela de contexto, compactação, pesquisa
  - `api_media.MediaApi`           geração direta, histórico, galeria
  - `api_workspaces.WorkspaceApi`  projetos e conversas
  - `api_providers.ProvidersApi`   provedores e modelos
  - `api_mcp.McpApi`               MCP, ferramentas numa pasta, presets
  - `api_system.SystemApi`         diagnóstico, atualizações, browser, bancada
  - `api_semantic.SemanticApi`     pesquisa de código por significado (embeddings)
  - `api_knowledge.KnowledgeApi`   base de conhecimento por projeto (notas do agente/utilizador)
  - `api_library.LibraryApi`       biblioteca de projectos de referência (consultada em qualquer conversa)
Funções sem estado: `api_helpers.py` e `chat_messages.py`. Os métodos públicos
(sem `_`) são o contrato com a interface: ver `tests/test_bridge_contract.py`.
"""

from __future__ import annotations

import collections
import json
import shutil
import sys
import threading
import uuid

import command_safety
import config
import rig
import integration_catalog
import folder_tools
import providers
from terminal import PowerShellSession
from terminal_interactive import InteractiveShell
from mcp_bridge import MCPManager
from mcp_oauth import OAuthJobs
import work_proof
import project_memory
from api_agent import project_memory_on
from tool_catalog import BROWSER_TOOLS, LOCAL_TOOLS, CODING_TOOLS, AGENT_TOOLS, MODEL3D_TOOLS, REPORT_TOOLS, RIG_TOOLS, _AGENT_TOOLS
from agent_runtime import PROFILES,READ_TOOLS,AgentTasks
import project_validation
import system_diagnostics
import knowledge
import work_reports
from release_updates import Updates
from app_version import VERSION
from coding_lsp import LanguageServers
from command_jobs import CommandJobs
from api_operations import OperationsApi
from api_context import ContextApi
from api_media import MediaApi
from api_agent import AgentApi
from api_code import CodeApi
from api_chat import ChatApi
from api_mcp import McpApi
from api_knowledge import KnowledgeApi
from api_library import LibraryApi
from api_semantic import SemanticApi
from api_providers import ProvidersApi
from api_system import SystemApi
from api_workspaces import WorkspaceApi
from api_helpers import (
    APPROVAL_TIMEOUT,
    MODEL_SLOTS,
    _ok,
    _err,
    _sanitize_provider,
    _sanitize_project,
    _sanitize_conv,
    _open_in_file_manager,
    _fmt_exc,
)

# Reexportados: os testes usam estes nomes como ``api.<nome>``.
import agent_isolation  # noqa: F401,E402
from api_helpers import _agent_cwd, _resolve_agent_model, _resolve_in_scope  # noqa: F401,E402
from chat_messages import _build_model_messages, _load_conversation, _save_attachments, _save_conversation  # noqa: F401,E402


MAX_INTERJECTIONS = 5            # mensagens a meio do trabalho que podem ficar à espera
MAX_INTERJECTION_CHARS = 8000    # tamanho máximo de cada uma


class Api(SystemApi, McpApi, WorkspaceApi, ProvidersApi, OperationsApi, ContextApi, MediaApi, AgentApi, CodeApi, ChatApi, SemanticApi, KnowledgeApi, LibraryApi):
    def __init__(self):
        self._terminal = PowerShellSession()
        self._shell = InteractiveShell()
        self._mcp = MCPManager()
        self._folder_tools = folder_tools.FolderTools()
        self._presets = integration_catalog.PresetCatalog(on_success=self._component_success)
        self._oauth = OAuthJobs(on_success=self._mcp.reset)
        self._browser = None
        self._window = None  # definido por app.py
        self._approvals = {}  # req_id -> {"event": Event, "decision": str|None}
        self._approved_categories = set()  # allowlist por sessão (modo "writes")
        self._live_agent_ctxs = collections.deque(maxlen=32)  # contextos dos pedidos a decorrer (conversa e subagentes)
        self._cancel_chat = threading.Event()
        self._chat_active = False   # há um pedido de conversa a decorrer (para aceitar mensagens a meio)
        self._interjections = collections.deque()   # mensagens que o utilizador escreveu enquanto o modelo trabalha
        self._lsp=LanguageServers()
        self._code_reads={}
        self._code_lock=threading.RLock()
        self._code_turns=set()
        self._turn_lock=threading.RLock();self._active_contexts=set()
        self._tasks=AgentTasks(self._run_subagent)
        self._commands=CommandJobs()
        self._validations=project_validation.ValidationRuns(self._commands)
        self._updates=Updates();self._provider_tests=system_diagnostics.ProviderTests()

    # ------------------------------------------------------------------ #
    # Estado / config
    # ------------------------------------------------------------------ #
    def get_state(self) -> dict:
        try:
            cfg = config.load_config()
            if self._ensure_context(cfg):
                config.save_config(cfg)
            caps = {k: providers.family_caps(k) for k in providers.available_kinds()}
            _meta_dir, out_dir = config.resolve_context(cfg)
            convs = sorted(cfg.get("conversations", []), key=lambda c: c.get("updated_at", ""), reverse=True)
            convs = sorted(convs, key=lambda c: bool(c.get("pinned", False)), reverse=True)
            projects = sorted(cfg.get("projects", []), key=lambda p: (not bool(p.get("pinned", False)), (p.get("name", "") or "").lower()))
            return _ok(
                # a rig só entra na lista (e na barra de modelos) enquanto está ligada
                # um provedor só de imagem e vídeo (Replicate, fal.ai, Kie.ai) que uma configuração antiga ainda tenha não se mostra
                providers=[_sanitize_provider(p) for p in cfg.get("providers", []) if providers.known(p.get("kind", "")) and (not p.get("rig") or p.get("enabled"))],
                rig=rig.state(cfg),
                projects=[_sanitize_project(p) for p in projects],
                active_project_id=cfg.get("active_project_id", ""),
                conversations=[_sanitize_conv(c) for c in convs],
                active_conversation_id=cfg.get("active_conversation_id", ""),
                output_dir=str(out_dir),
                selections={t: cfg.get(t, {}) for t in MODEL_SLOTS},
                preferences=cfg.get("preferences", {}),
                kinds=providers.available_kinds(),
                kind_caps=caps,
                kind_details=providers.provider_presets(),
                config_path=str(config.config_path()),
                app_version=VERSION,
                conversations_root=str(config.conversations_root()),
                projects_root=str(config.projects_root()),
            )
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def set_output_dir(self, path: str) -> dict:
        try:
            cfg = config.load_config()
            cfg["output_dir"] = (path or "").strip() or config.default_output_dir()
            config.save_config(cfg)
            return self.get_state()
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def open_output_dir(self) -> dict:
        """Abre a pasta de saída do contexto ativo (projeto ou padrão)."""
        try:
            cfg = config.load_config()
            _meta_dir, out_dir = config.resolve_context(cfg)
            out_dir.mkdir(parents=True, exist_ok=True)
            _open_in_file_manager(out_dir)
            return _ok()
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def _rig_tools_available(self, cfg) -> bool:
        """A rig está ligada e esta chave é de administrador (único caso em que o agente pode correr lá)."""
        try:
            import rig
            provider = rig.find(cfg) or {}
            return bool(provider.get('enabled') and provider.get('admin'))
        except Exception:
            return False

    def _available_tools(self, cfg, agent_ctx, connect=True):
        rig_on = self._rig_tools_available(cfg)
        if agent_ctx.get('readonly'):
            candidates=list(LOCAL_TOOLS.values())
            if rig_on:candidates += list(RIG_TOOLS.values())  # só rig_temp_listar passa o filtro READ_TOOLS
            if agent_ctx.get('on'):candidates += [*_AGENT_TOOLS.values(),*CODING_TOOLS.values(),*AGENT_TOOLS.values()]
            if agent_ctx.get('on') and knowledge.available(cfg,connect):candidates += [knowledge.definition(cfg)]
            return self._library_filter_tools(self._semantic_filter_tools(cfg, agent_ctx, [t for t in candidates if t['function']['name'] in READ_TOOLS]))
        tools = []
        if agent_ctx["on"]:
            tools += list(_AGENT_TOOLS.values())
        tools += [tool for name, tool in LOCAL_TOOLS.items() if name != "git_consultar" or shutil.which("git")]
        if self._window is not None and sys.platform == "win32":
            tools += list(BROWSER_TOOLS.values())
        if agent_ctx.get('on') and rig_on:tools += list(RIG_TOOLS.values())
        if agent_ctx.get('on') and work_reports.target(cfg):tools += list(MODEL3D_TOOLS.values())  # qualquer chave do porteiro, não só a do dono
        if agent_ctx.get('on') and agent_ctx.get('share_reports', True) and not agent_ctx.get('subagent') and work_reports.target(cfg):tools += list(REPORT_TOOLS.values())
        if agent_ctx.get('on') and knowledge.available(cfg,connect):tools += [knowledge.definition(cfg)]
        if agent_ctx.get('on'):tools += [t for n,t in CODING_TOOLS.items() if (n!=work_proof.TOOL or (agent_ctx.get('prove',True) and not agent_ctx.get('voice')))
                                        and (n!=project_memory.TOOL or project_memory_on(agent_ctx))]
        if agent_ctx.get('on'):tools += list(AGENT_TOOLS.values())
        _meta, workspace = config.resolve_context(cfg)
        tools += self._mcp.tools(cfg.get("mcp_servers", []), str(workspace.resolve()), connect=connect)
        tools += folder_tools.tool_definitions(folder_tools.scan(cfg))
        return self._library_filter_tools(self._semantic_filter_tools(cfg, agent_ctx, tools))

    def _preset_status(self, cfg):
        presets = self._presets.status(cfg)
        server_list = [s for s in cfg.get("mcp_servers", []) if isinstance(s, dict) and s.get("id")]
        states = {s["id"]: s for s in self._mcp.status(server_list)}
        for preset in presets:
            server_id = preset.get("server_id")
            if server_id and server_id in states:
                preset["server"] = states[server_id]
        return presets

    def terminal_execute(self, command: str) -> dict:
        """Comandos introduzidos pelo utilizador na consola integrada."""
        try:
            if sys.platform != "win32":
                return _err("A consola integrada requer Windows e PowerShell.")
            command = (command or "").strip()
            if not command:
                return _err("Escreve um comando.")
            cfg = config.load_config()
            _meta, output_dir = config.resolve_context(cfg)
            return _ok(**self._terminal.execute(command, str(output_dir.resolve())))
        except Exception as exc:
            return _err(_fmt_exc(exc))

    def terminal_send(self, text: str) -> dict:
        """Terminal interativo: envia uma linha (comando, ou entrada do programa a correr)."""
        try:
            if sys.platform != "win32":
                return _err("A consola integrada requer Windows e PowerShell.")
            cfg = config.load_config()
            _meta, output_dir = config.resolve_context(cfg)
            return _ok(**self._shell.send(str(text or ""), str(output_dir.resolve())))
        except Exception as exc:
            return _err(str(exc))

    def terminal_read(self, cursor: int = 0) -> dict:
        """Terminal interativo: saída desde ``cursor`` e estado (ocupado, pasta, código de saída)."""
        try:
            return _ok(**self._shell.read(cursor))
        except Exception as exc:
            return _err(str(exc))

    def terminal_stop(self) -> dict:
        """Terminal interativo: interrompe o que está a correr."""
        try:
            return _ok(**self._shell.stop())
        except Exception as exc:
            return _err(str(exc))

    def set_preference(self, key: str, value) -> dict:
        try:
            if key=='agent_profile' and value not in PROFILES:return _err('Perfil de agente inválido.')
            if key=='voice_reply':  # só enquanto a conversa por voz está ligada; não se guarda em disco
                self._voice_reply=bool(value)
                import voice_output
                import voice_owner
                if value:
                    threading.Thread(target=voice_output.warm,args=(folder_tools.root(),config.load_config().get('preferences',{}).get('voice_name','')),name='voz-aquecer',daemon=True).start()
                    if config.load_config().get('preferences',{}).get('voice_owner_only'):threading.Thread(target=voice_owner.warm,args=(folder_tools.root(),),name='voz-dono-aquecer',daemon=True).start()
                else:
                    voice_output.close()  # a voz fica carregada só enquanto a conversa está ligada
                    voice_owner.close()
                return _ok()
            if key=='voice_server':
                import voice_input
                try:value=voice_input.server_address(value)
                except voice_input.VoiceError as exc:return _err(str(exc))
            if key=='voice_name' and (not isinstance(value,str) or len(value)>120 or any(c in value for c in '/\\:*?"<>|')):return _err('Voz inválida.')
            if key=='agent_name':
                if not isinstance(value,str) or len(value)>40:return _err('Nome do agente inválido (até 40 caracteres).')
                value=value.strip()
            if key in ('voice_owner_only','voice_use_name'):value=bool(value)
            if key=='voice_owner_level' and value not in ('tolerante','normal','exigente'):return _err('Rigor do reconhecimento da voz inválido.')
            if key=='voice_listen_seconds':
                try:value=int(value)
                except (TypeError,ValueError):return _err('Tempo de escuta inválido (2 a 30 segundos).')
                if not 2<=value<=30:return _err('Tempo de escuta inválido (2 a 30 segundos).')
            if key=='browser_width':  # largura do painel do browser, arrastada pelo utilizador (px)
                try:value=int(value)
                except (TypeError,ValueError):return _err('Largura do browser inválida (300 a 4000 px).')
                if not 300<=value<=4000:return _err('Largura do browser inválida (300 a 4000 px).')
            if key=='personality' and value not in ('neutra','sociavel','sarcastico','bruto','profissional'):return _err('Personalidade inválida.')
            if key=='voice_tone' and value not in ('normal','grave','muito_grave','profunda'):return _err('Tom de voz inválido.')
            if key=='voice_engine' and value not in ('piper','edge'):return _err('Motor de voz inválido.')
            if key=='edge_voice' and value not in ('pt-PT-RaquelNeural','pt-PT-DuarteNeural'):return _err('Voz natural inválida.')
            if key=='help_max_calls':  # pedidos de ajuda por pedido; 0 = sem limite
                import help_model
                try:value=int(value)
                except (TypeError,ValueError):return _err('Limite de pedidos de ajuda inválido.')
                if value not in help_model.LIMITS:return _err('Limite de pedidos de ajuda inválido.')
            if key=='help_mode' and value not in ('takeover','advice'):return _err('Modo de ajuda inválido.')
            if key=='picker_type' and value not in ('chat','code'):return _err('Tipo de modelo inválido.')
            if key == "mcp_profile" and value not in config.MCP_PROFILES:
                return _err("Perfil de integrações inválido.")
            if key == "theme" and value not in ("system", "dark", "light"):
                return _err("Tema inválido.")
            if key == "density" and value not in ("comfortable", "compact"):
                return _err("Densidade inválida.")
            cfg = config.load_config()
            cfg.setdefault("preferences", {})[key] = value
            config.save_config(cfg)
            return self.get_state()
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def clipboard_text(self) -> dict:
        """Texto da área de transferência, para o «Colar» do clique direito na caixa de mensagem."""
        try:
            import clipboard
            return _ok(text=clipboard.read_text())
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))

    def get_lessons(self) -> dict:
        """As lições que o modelo guardou (Configurações → Agente)."""
        import lessons
        return {"ok": True, "lessons": lessons.all_lessons()[::-1]}

    def get_sent_reports(self) -> dict:
        """Os relatórios de trabalhos que esta app enviou para a rig (Configurações → Agente)."""
        import work_reports
        return {"ok": True, "reports": work_reports.sent()[::-1]}

    def get_failures(self) -> dict:
        """Os trabalhos que o modelo não conseguiu acabar: os da rig e os que ainda esperam envio (Configurações → Agente)."""
        import failure_log
        where = self._failures_target()
        found = failure_log.rows(where)
        failure_log.deliver(where)
        return {"ok": True, "failures": found["falhas"], "rig": found["rig"]}

    @staticmethod
    def _failures_target():
        import work_reports
        cfg = config.load_config()
        return work_reports.target(cfg) if cfg["preferences"]["agent"].get("share_reports", True) else None

    def clear_failures(self) -> dict:
        import failure_log
        try:
            if not failure_log.clear(self._failures_target()):
                return _err("A rig não respondeu ou não deixa esta chave apagar o registo. Não foi apagado nada.")
        except Exception as exc:  # noqa: BLE001
            return _err(str(exc))
        return self.get_failures()

    def forget_lesson(self, lesson_id: str) -> dict:
        import lessons
        lessons.forget(str(lesson_id or ""))
        return self.get_lessons()

    def set_agent_settings(self, data: dict) -> dict:
        """Liga/desliga o agente e define âmbito e modo de aprovação."""
        try:
            cfg = config.load_config()
            prefs = cfg.setdefault("preferences", {})
            ag = config.normalize_agent(prefs)
            if "enabled" in data:
                ag["enabled"] = bool(data["enabled"])
            if data.get("scope") in config._AGENT_SCOPES:
                ag["scope"] = data["scope"]
            if data.get("approval") in config._AGENT_APPROVALS:
                ag["approval"] = data["approval"]
            if "confirm_dangerous" in data:
                ag["confirm_dangerous"] = bool(data["confirm_dangerous"])
            if "final_review" in data:
                ag["final_review"] = bool(data["final_review"])
            for key in ("plan_first", "learn", "look_first", "prove", "share_reports", "project_memory"):
                if key in data:
                    ag[key] = bool(data[key])
            prefs["agent"] = ag
            config.save_config(cfg)
            # Mudar definições limpa a allowlist da sessão.
            self._approved_categories.clear()
            self._apply_agent_settings_live(cfg, ag)
            return self.get_state()
        except Exception as exc:  # noqa: BLE001
            return _err(_fmt_exc(exc))

    def _apply_agent_settings_live(self, cfg: dict, ag: dict) -> None:
        """Aplica já o modo novo aos pedidos que estão a decorrer (pedido do user, 03/12/2026: ao passar para «correr tudo
        sem perguntar» com o agente a trabalhar, a regra «deve entrar imediatamente em funcionamento»). Cada pedido guarda
        uma cópia das definições ao começar; aqui atualizam-se essas cópias e, se o modo novo for «auto», respondem-se os
        cartões de aprovação que estavam à espera. Os «perigoso» e os das ferramentas MCP/de pasta (sempre perguntados,
        por definição própria) continuam à espera do utilizador."""
        try:
            fresh = self._agent_context(cfg)
        except Exception:  # noqa: BLE001
            fresh = {}
        for ctx in list(self._live_agent_ctxs):
            ctx["confirm_dangerous"] = ag["confirm_dangerous"]
            ctx["final_review"] = ag.get("final_review", True)
            ctx["plan_first"] = ag.get("plan_first", True)
            ctx["project_memory"] = ag.get("project_memory", True)
            ctx["look_first"] = ag.get("look_first", True)
            ctx["prove"] = ag.get("prove", True)
            ctx["learn"] = ag.get("learn", True)
            ctx["share_reports"] = ag.get("share_reports", True)
            if "_project" in ctx:  # pedido da conversa: o âmbito também muda (a pasta-base acompanha-o)
                ctx["approval"] = ag["approval"]
                if fresh.get("on") and ctx.get("on"):
                    ctx["scope"], ctx["base"] = fresh["scope"], fresh["base"]
            elif ctx.get("profile") == "build":  # subagente que escreve: fica na sua área isolada, só muda a aprovação
                ctx["approval"] = ag["approval"]
        if ag["approval"] == "auto":
            for rec in list(self._approvals.values()):
                category = rec.get("category", "dangerous")
                if category != "dangerous" and not category.startswith(("mcp:", "folder:")):
                    rec["decision"] = "allow"
                    rec["event"].set()

    # ------------------------------------------------------------------ #
    # Aprovação (chamada pelo frontend)
    # ------------------------------------------------------------------ #
    def respond_approval(self, req_id: str, decision: str) -> dict:
        rec = self._approvals.get(req_id)
        if rec:
            rec["decision"] = decision
            rec["event"].set()
        return _ok()

    def cancel_chat(self) -> dict:
        self._cancel_chat.set()
        return _ok()

    def chat_interject(self, text: str) -> dict:
        """Mensagem escrita enquanto o modelo trabalha (0.7.39): fica em fila e o ciclo da conversa entrega-a ao modelo
        antes da ronda seguinte, sem parar o pedido. Só texto."""
        text = str(text or "").strip()
        if not text:
            return _err("Escreve a mensagem a enviar.")
        if not self._chat_active or self._cancel_chat.is_set():
            return _err("O modelo já não está a trabalhar: envia a mensagem normalmente.")
        if len(self._interjections) >= MAX_INTERJECTIONS:
            return _err("Já há %d mensagens à espera de serem lidas pelo modelo." % MAX_INTERJECTIONS)
        self._interjections.append(text[:MAX_INTERJECTION_CHARS])
        return _ok(queued=len(self._interjections))

    # ------------------------------------------------------------------ #
    # Aprovação (bloqueante, à espera do frontend)
    # ------------------------------------------------------------------ #
    def _approve(self, category: str, summary: str, detail: str, agent_ctx: dict) -> bool:
        mode = agent_ctx.get("approval", "each")
        if category in self._approved_categories:
            return True
        if mode == "auto":
            return True
        decision = self._ask_approval(category, summary, detail)
        if decision in ("allow", "session"):
            if mode == "writes" or decision == "session":
                self._approved_categories.add(category)
            return True
        return False

    def _approve_command(self, command: str, summary: str, detail: str, agent_ctx: dict) -> bool:
        """Aprovação de um comando do agente.

        Um comando com padrões perigosos (``command_safety``) pede SEMPRE
        confirmação, com o motivo, mesmo em modo "auto" ou depois de "permitir
        nesta sessão"; essa autorização vale só para esse comando. Sem janela
        para confirmar, é recusado. Os restantes seguem ``_approve``.
        """
        if agent_ctx.get("confirm_dangerous", True):
            reasons = command_safety.assess(command, agent_ctx.get("base"))
            if reasons:
                warning = detail + "\n\nPede confirmação porque:\n" + "\n".join("- " + reason for reason in reasons)
                decision = self._ask_approval("dangerous", "Comando perigoso — confirmação obrigatória", warning)
                return decision in ("allow", "session")
        return self._approve("command", summary, detail, agent_ctx)

    def _ask_approval(self, category: str, summary: str, detail: str) -> str:
        """Mostra o cartão de aprovação e espera pela decisão do utilizador."""
        if self._window is None:
            return "deny"  # sem UI não há como confirmar -> recusa (seguro)
        req_id = uuid.uuid4().hex
        event = threading.Event()
        self._approvals[req_id] = {"event": event, "decision": None, "category": category}
        payload = json.dumps(
            {"id": req_id, "category": category, "summary": summary, "detail": detail},
            ensure_ascii=False,
        )
        try:
            self._window.evaluate_js(f"window.showApproval({payload})")
        except Exception:  # noqa: BLE001
            self._approvals.pop(req_id, None)
            return "deny"
        # o mesmo cartão vai para os telemóveis ligados pelo acesso remoto, que também podem responder
        self._remote('approval_asked', {"id": req_id, "category": category, "summary": summary, "detail": detail})
        allowed = event.wait(APPROVAL_TIMEOUT)
        rec = self._approvals.pop(req_id, {})
        self._remote('approval_done', req_id)
        if allowed:
            try:  # respondido no telemóvel: o cartão da janela também se fecha
                self._window.evaluate_js("window.hideApproval && window.hideApproval()")
            except Exception:  # noqa: BLE001
                pass
        if not allowed:
            try:
                self._window.evaluate_js("window.hideApproval && window.hideApproval()")
            except Exception:  # noqa: BLE001
                pass
            return "deny"
        return rec.get("decision") or "deny"
