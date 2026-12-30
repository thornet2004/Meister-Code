"""Verificação de rede (0.7.93): que portas TCP estão abertas numa máquina ou na rede local do utilizador.

Ferramenta `rede_verificar`, do lado da defesa: serve para o utilizador ver o que as máquinas DELE expõem (a rig, o PC,
o router, uma câmara). Regras fixas, que o modelo não pode contornar:

- só endereços privados (10/8, 172.16/12, 192.168/16, ligação local e a própria máquina); um endereço público é recusado,
  e um nome que resolva para um endereço público também;
- uma rede inteira só até 256 endereços (/24) e só com as portas mais comuns;
- só ligações TCP normais e pedidos de leitura (ler o que o serviço diz ao ligar; um GET a um serviço web). Não tenta
  palavras-passe, não envia comandos, não explora nada;
- cada verificação pede confirmação ao utilizador (ver api_chat.py).

Diz o que está ABERTO, não diz que uma máquina «está segura»: uma porta fechada pode estar só filtrada, e não vê UDP.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

TOOL = "rede_verificar"
MAX_HOSTS = 256          # uma rede /24
MAX_PORTS_HOST = 4096    # numa só máquina
MAX_PORTS_NET = 64       # numa rede inteira
CONNECT_TIMEOUT = 0.6
READ_TIMEOUT = 1.2
DEADLINE = 90.0          # segundos por verificação; o que não couber é dito
WORKERS = 128

# porta -> (serviço, nota de atenção ou '')
PORTS = {
    21: ("FTP", "sem cifra: nomes e palavras-passe passam em claro na rede"),
    22: ("SSH", ""),
    23: ("Telnet", "sem cifra: tudo o que se escreve, incluindo palavras-passe, passa em claro"),
    25: ("SMTP (correio)", ""),
    53: ("DNS", ""),
    80: ("Web (HTTP)", ""),
    110: ("POP3 (correio)", "sem cifra"),
    135: ("RPC do Windows", ""),
    139: ("NetBIOS (partilhas do Windows)", "partilha de ficheiros visível na rede: confirmar que pede palavra-passe"),
    143: ("IMAP (correio)", "sem cifra"),
    443: ("Web (HTTPS)", ""),
    445: ("SMB (partilha de ficheiros)", "partilha de ficheiros visível na rede: confirmar que pede palavra-passe"),
    554: ("RTSP (câmaras)", "imagem de câmara acessível na rede: confirmar que pede palavra-passe"),
    631: ("Impressão (IPP)", ""),
    1234: ("LM Studio", "servidor de modelos: normalmente responde sem chave a quem estiver na rede"),
    1433: ("SQL Server", "base de dados acessível pela rede"),
    1883: ("MQTT", "mensagens de dispositivos: muitas vezes sem autenticação"),
    2049: ("NFS", "partilha de ficheiros: confirmar a quem está aberta"),
    2375: ("API do Docker", "sem cifra nem autenticação: quem lhe chega controla a máquina"),
    3000: ("Web (desenvolvimento)", ""),
    3306: ("MySQL/MariaDB", "base de dados acessível pela rede"),
    3389: ("Ambiente de trabalho remoto (RDP)", "acesso remoto ao ecrã: alvo habitual de tentativas de palavras-passe"),
    5000: ("Web", ""),
    5432: ("PostgreSQL", "base de dados acessível pela rede"),
    5900: ("VNC", "acesso remoto ao ecrã, muitas vezes com palavra-passe fraca ou sem cifra"),
    5985: ("WinRM", "administração remota do Windows"),
    6379: ("Redis", "base de dados acessível pela rede, por omissão sem palavra-passe"),
    7860: ("Web (Gradio)", "interface de IA: normalmente sem autenticação"),
    8000: ("Web", ""),
    8080: ("Web", ""),
    8081: ("Web", ""),
    8090: ("Web", ""),
    8188: ("ComfyUI", "gera imagens e corre fluxos: normalmente sem autenticação"),
    8443: ("Web (HTTPS)", ""),
    8888: ("Web (Jupyter)", "se for um Jupyter sem senha, quem lhe chega corre código na máquina"),
    9000: ("Web", ""),
    9090: ("Web", ""),
    9100: ("Impressora (porta direta)", ""),
    9200: ("Elasticsearch", "base de dados acessível pela rede, por omissão sem autenticação"),
    11434: ("Ollama", "servidor de modelos: por omissão responde sem chave a quem estiver na rede"),
    27017: ("MongoDB", "base de dados acessível pela rede"),
}
COMMON = tuple(sorted(PORTS))
SPEAKS_FIRST = {21, 22, 23, 25, 110, 143, 3306, 5900}     # o serviço apresenta-se ao ligar
PLAIN_WEB = {80, 3000, 5000, 7860, 8000, 8080, 8081, 8090, 8188, 8888, 9000, 9090, 9200, 11434, 1234, 2375}
TLS_WEB = {443, 8443}
MODEL_PORTS = {1234, 11434}
MODEL_PATHS = ("/v1/models", "/api/tags")                 # listas de modelos (OpenAI/llama.cpp/LM Studio e Ollama)


class NetworkCheckError(ValueError):
    pass


def local_address() -> str:
    """O endereço deste PC na rede local (não envia nada: só pergunta ao sistema por onde sairia)."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def _allowed(address: ipaddress.IPv4Address) -> bool:
    return address.is_private or address.is_loopback or address.is_link_local


def targets(target: str) -> tuple[list[str], str]:
    """Os endereços a ver e como descrever o alvo. Recusa tudo o que não seja da rede privada."""
    text = str(target or "").strip()
    if not text:
        raise NetworkCheckError("Falta o alvo: um endereço (192.168.1.50), um nome, uma rede (192.168.1.0/24) ou «rede» para a rede local deste PC.")
    if text.lower() in ("rede", "rede local", "local", "lan"):
        mine = local_address()
        if mine.startswith("127."):
            raise NetworkCheckError("Este PC não parece estar ligado a nenhuma rede local.")
        text = str(ipaddress.ip_network(mine + "/24", strict=False))
    if "/" in text:
        try:
            network = ipaddress.ip_network(text, strict=False)
        except ValueError:
            raise NetworkCheckError("Rede inválida: %s. Exemplo: 192.168.1.0/24." % text) from None
        if network.version != 4:
            raise NetworkCheckError("Só redes IPv4.")
        if network.num_addresses > MAX_HOSTS:
            raise NetworkCheckError("Rede demasiado grande: no máximo %d endereços (/24)." % MAX_HOSTS)
        if not _allowed(network.network_address) or not _allowed(network.broadcast_address):
            raise NetworkCheckError("%s não é uma rede privada. Esta ferramenta só verifica redes locais." % network)
        hosts = [str(h) for h in network.hosts()] or [str(network.network_address)]
        return hosts, "rede %s (%d endereços)" % (network, len(hosts))
    try:
        address = ipaddress.ip_address(text)
        label = text
    except ValueError:
        if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?", text):
            raise NetworkCheckError("Alvo inválido: %s." % text[:80]) from None
        try:
            address = ipaddress.ip_address(socket.gethostbyname(text))
        except (OSError, ValueError):
            raise NetworkCheckError("Não consegui encontrar a máquina «%s» na rede." % text) from None
        label = "%s (%s)" % (text, address)
    if address.version != 4:
        raise NetworkCheckError("Só endereços IPv4.")
    if not _allowed(address):
        raise NetworkCheckError("%s é um endereço público. Esta ferramenta só verifica máquinas da rede local." % label)
    return [str(address)], label


def ports(spec, single: bool) -> list[int]:
    """As portas a ver: «comuns» (por omissão) ou uma lista como «22,80,8000-8100»."""
    text = str(spec or "").strip().lower()
    if text in ("", "comuns", "comum", "principais"):
        return list(COMMON)
    chosen = set()
    for part in re.split(r"[,\s;]+", text):
        if not part:
            continue
        match = re.fullmatch(r"(\d{1,5})(?:-(\d{1,5}))?", part)
        if not match:
            raise NetworkCheckError("Portas inválidas: «%s». Exemplos: comuns · 22,80,443 · 8000-8100." % part[:40])
        first, last = int(match.group(1)), int(match.group(2) or match.group(1))
        if not 1 <= first <= last <= 65535:
            raise NetworkCheckError("Portas fora do intervalo 1–65535: %s." % part)
        if last - first >= MAX_PORTS_HOST:
            raise NetworkCheckError("Intervalo demasiado grande: no máximo %d portas de cada vez." % MAX_PORTS_HOST)
        chosen.update(range(first, last + 1))
    limit = MAX_PORTS_HOST if single else MAX_PORTS_NET
    if len(chosen) > limit:
        raise NetworkCheckError("Portas a mais: no máximo %d %s." % (limit, "numa máquina" if single else "numa rede inteira (usa «comuns» ou escolhe menos)"))
    return sorted(chosen)


def _open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT):
            return True
    except OSError:
        return False


def _clean(raw: bytes, limit: int = 120) -> str:
    text = raw.decode("utf-8", "replace")
    return re.sub(r"\s+", " ", "".join(c if c.isprintable() or c.isspace() else "·" for c in text)).strip()[:limit]


def _greeting(host: str, port: int) -> str:
    """O que o serviço diz sozinho ao ligar (o SSH e o FTP dizem a versão)."""
    try:
        with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT) as conn:
            conn.settimeout(READ_TIMEOUT)
            return _clean(conn.recv(200))
    except OSError:
        return ""


def _http(host: str, port: int, path: str, tls: bool) -> tuple[int, dict, bytes]:
    """Um GET simples, sem seguir redirecionamentos. Devolve (estado, cabeçalhos, início do corpo); (0, {}, b'') se falhar."""
    try:
        conn = socket.create_connection((host, port), timeout=CONNECT_TIMEOUT)
    except OSError:
        return 0, {}, b""
    data = b""
    try:
        if tls:
            context = ssl.create_default_context()
            context.check_hostname = False          # só para ler o que o serviço diz; nada de confiança é dado a esta ligação
            context.verify_mode = ssl.CERT_NONE
            conn = context.wrap_socket(conn, server_hostname=host)
        conn.settimeout(READ_TIMEOUT)
        conn.sendall(("GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: verificacao-de-rede\r\nAccept: */*\r\n\r\n" % (path, host)).encode("ascii"))
        while len(data) < 8192:
            chunk = conn.recv(4096)
            if not chunk:
                break
            data += chunk
    except (OSError, ssl.SSLError):
        pass   # fica o que já tinha chegado
    finally:
        try:
            conn.close()
        except OSError:
            pass
    head, _, body = data.partition(b"\r\n\r\n")
    lines = head.decode("latin-1", "replace").split("\r\n")
    status = re.match(r"HTTP/\d\.\d (\d{3})", lines[0] if lines else "")
    if not status:
        return 0, {}, b""
    headers = {}
    for line in lines[1:]:
        key, sep, value = line.partition(":")
        if sep:
            headers[key.strip().lower()] = value.strip()
    return int(status.group(1)), headers, body


def _web(host: str, port: int) -> tuple[str, list[str]]:
    """O que um serviço web diz de si, e se serve a lista de modelos sem chave."""
    tls = port in TLS_WEB
    status, headers, body = _http(host, port, "/", tls)
    if not status and not tls:
        tls = True
        status, headers, body = _http(host, port, "/", tls)
    if not status:
        return "", []
    said = ["responde %d" % status]
    if headers.get("server"):
        said.append("servidor «%s»" % _clean(headers["server"].encode("latin-1", "replace"), 60))
    title = re.search(rb"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    if title:
        said.append("página «%s»" % _clean(title.group(1), 60))
    notes = []
    if status in (301, 302, 307, 308) and headers.get("location", "").startswith("https://") and not tls:
        said.append("encaminha para HTTPS")
    for path in MODEL_PATHS:
        code, _headers, answer = _http(host, port, path, tls)
        if code == 200:
            try:
                listing = json.loads(answer.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(listing, dict) and ("data" in listing or "models" in listing):
                notes.append("a lista de modelos (%s) responde SEM chave: quem estiver na rede pode usar este servidor de IA" % path)
                break
        elif code in (401, 403) and path == MODEL_PATHS[0]:
            said.append("a lista de modelos pede chave")
            break
    return ("HTTPS, " if tls else "") + ", ".join(said), notes


def _describe(host: str, port: int) -> dict:
    service, note = PORTS.get(port, ("", ""))
    info, notes = "", [note] if note else []
    if port in SPEAKS_FIRST:
        info = _greeting(host, port)
    elif port in PLAIN_WEB or port in TLS_WEB or not service:
        info, extra = _web(host, port)
        if extra or "a lista de modelos pede chave" in info:
            # o que foi medido substitui o «normalmente» das portas de servidores de modelos
            notes = ([] if port in MODEL_PORTS else notes) + extra
        if not info and not service:
            info = _greeting(host, port)
    return dict(port=port, service=service or "serviço não identificado", info=info, notes=notes)


def _name(host: str) -> str:
    try:
        return socket.gethostbyaddr(host)[0]
    except OSError:
        return ""


def scan(target: str, port_spec=None, cancel=None) -> dict:
    """Faz a verificação. `cancel` é uma função que devolve True quando o utilizador parou o pedido."""
    hosts, label = targets(target)
    wanted = ports(port_spec, single=len(hosts) == 1)
    started = time.monotonic()
    stop = lambda: (cancel and cancel()) or time.monotonic() - started > DEADLINE  # noqa: E731
    found: dict[str, list[int]] = {}
    checked = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        def probe(pair):
            return (pair, None) if stop() else (pair, _open(*pair))
        jobs = [pool.submit(probe, (h, p)) for h in hosts for p in wanted]
        for job in as_completed(jobs):
            (host, port), result = job.result()
            if result is None:
                continue
            checked += 1
            if result:
                found.setdefault(host, []).append(port)
        details = {h: list(pool.map(lambda p, h=h: _describe(h, p), sorted(ps))) for h, ps in found.items()} if not (cancel and cancel()) else {}
        names = dict(zip(found, pool.map(_name, found))) if len(found) <= 64 else {}
    return dict(label=label, hosts=len(hosts), ports=len(wanted), checked=checked, total=len(hosts) * len(wanted),
                found=details, names=names, mine=local_address(), seconds=time.monotonic() - started)


def report(result: dict) -> str:
    lines = ["Verificação de %s: %d porta(s) TCP por máquina, em %.0f s." % (result["label"], result["ports"], result["seconds"])]
    if result["checked"] < result["total"]:
        lines.append("INCOMPLETA: só foram vistas %d de %d ligações (tempo esgotado ou pedido parado). Repete com menos portas ou menos máquinas." % (result["checked"], result["total"]))
    found = result["found"]
    if not found:
        lines.append("Nenhuma porta aberta encontrada." if result["hosts"] == 1 else "Nenhuma máquina respondeu nestas portas.")
    attention = 0
    for host in sorted(found, key=lambda h: tuple(int(x) for x in h.split("."))):
        title = host + (" (%s)" % result["names"][host] if result["names"].get(host) else "") + (" — este PC" if host == result["mine"] else "")
        lines.append("")
        lines.append(title)
        for item in found[host]:
            lines.append("  %d  %s%s" % (item["port"], item["service"], (": " + item["info"]) if item["info"] else ""))
            for note in item["notes"]:
                attention += 1
                lines.append("       ATENÇÃO: " + note)
    lines.append("")
    if result["hosts"] > 1:
        lines.append("%d máquina(s) com portas abertas em %d endereços; %d ponto(s) de atenção." % (len(found), result["hosts"], attention))
    else:
        lines.append("%d porta(s) aberta(s); %d ponto(s) de atenção." % (sum(len(v) for v in found.values()), attention))
    lines.append("Limites: só TCP e só as portas pedidas; uma porta que não aparece pode estar fechada ou filtrada por uma firewall; uma máquina sem "
                 "portas abertas não aparece. Uma porta aberta não é por si uma falha: é o que essa máquina oferece à rede. Não foram tentadas "
                 "palavras-passe nem enviado nada além de pedidos de leitura. Isto não prova que uma máquina está segura.")
    return "\n".join(lines)


def check(target: str, port_spec=None, cancel=None) -> str:
    return report(scan(target, port_spec, cancel))
