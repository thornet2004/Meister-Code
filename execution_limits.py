"""Orçamentos por pedido e deteção de chamadas sem progresso."""
import hashlib,json,re,time

# tokens: soma de todas as rondas do pedido. Eram 200 mil; num modelo local com a janela cheia isso são quatro rondas (pedido do user, 24/11/2026: 4 milhões).
# Tempo, tokens e chamadas: 0 = SEM LIMITE, e é o valor por omissão desde a 0.7.14 (pedido do user, 03/12/2026, à terceira vez que o
# pedido parou em «Limite de chamadas de ferramentas atingido»: «não há maneira de nos livrarmos disto»). Quem quiser um teto
# (p. ex. com um modelo pago) define-o em «Processos / Git» → «Limites por pedido». O botão Parar e o aviso de repetições continuam.
DEFAULTS=dict(seconds=0,tokens=0,tool_calls=0,cost=0,input_per_million=0,output_per_million=0)

# Repetições (0.7.43, pedido do user a 11/12/2026: «o modelo entra em loop às vezes, como podemos melhorar isso?»).
# Até à 0.7.42 só contava a chamada exatamente igual com o resultado exatamente igual. Agora contam também:
#   «similar»  a mesma chamada com um resultado que só muda em horas, durações ou endereços;
#   «error»    a mesma ferramenta a falhar com o mesmo erro, mesmo com argumentos diferentes;
#   «cycle»    um ciclo de 2 a 4 chamadas (editar → testar → editar → testar) repetido três vezes.
# O pedido NUNCA pára por repetição (pedido do user, 03/12/2026). O que muda é a força do aviso:
#   1.º aviso: texto no resultado; 2.º: a app pede um ponto de situação por escrito; 3.º em diante: a ferramenta fica suspensa
#   durante SUSPEND_ROUNDS rondas. Ao fim de CALM chamadas sem repetir, volta-se ao princípio.
POLLING=('processo_resultado','agente_resultado','lsp_diagnosticos','processos_listar','agentes_tarefas')
NEVER_SUSPENDED=POLLING+('tarefas_definir','prova_definir','licao_guardar','falha_registar','pedir_ajuda','memoria_guardar','nota_guardar')
SUSPEND_ROUNDS=3
CALM=25
FAILED=('Erro','Ação recusada','Não consegui','Não executada','Ferramenta desconhecida')
ADVICE=' Muda de abordagem: outros argumentos, outra ferramenta ou outro caminho. Se nada resultar, pára e explica ao utilizador o que te impede de avançar.'
NUDGE=('\n\n[AVISO DO SISTEMA: fizeste esta mesma chamada %d vezes e o resultado foi sempre igual; repetir não muda nada.'+ADVICE+']')
NUDGE_ERROR=('\n\n[AVISO DO SISTEMA: a ferramenta «%s» falhou %d vezes seguidas com o mesmo erro, mesmo mudando os argumentos; o problema não está nos pormenores '
             'que tens mudado. Lê o erro com atenção e confirma o que ele diz (o ficheiro existe? o texto a substituir está lá tal e qual?) antes de tentar outra vez.'+ADVICE+']')
NUDGE_CYCLE=('\n\n[AVISO DO SISTEMA: estás a repetir o mesmo ciclo de %d chamadas (%s) e já vais na %d.ª volta sem que nada mude. '
             'Fazer outra vez a mesma sequência vai dar o mesmo resultado.'+ADVICE+']')
SECOND=' [É o segundo aviso de repetição neste pedido.]'
SUSPENDED=' [A ferramenta «%s» fica suspensa nas próximas %d rondas: avança por outro caminho.]'
REFUSAL=('Não executada: a ferramenta «%s» está suspensa por mais %d ronda(s), porque a estavas a repetir sem progresso. '
         'Usa outra ferramenta ou outro caminho; se não houver, explica ao utilizador o que te impede de avançar.')
REFLECT=('[AVISO DO SISTEMA] Estás a repetir-te sem progresso. Antes de mais nada, escreve em três ou quatro linhas: (1) o que já tentaste, '
         '(2) porque é que não resultou, (3) o que vais fazer de DIFERENTE agora. Depois continua, por esse caminho novo. '
         'Se não vês outro caminho, diz ao utilizador o que te impede de avançar em vez de repetir.')
TEXT_LOOP=('[AVISO DO SISTEMA] A tua resposta entrou em repetição (o mesmo bloco de texto escrito várias vezes) e foi cortada. '
           'Não repitas o que já escreveste. Continua de onde ias com o passo seguinte; se já tinhas dito tudo, termina.')
MAX_TEXT_LOOPS=2   # cortes de texto repetido por pedido; ao seguinte o pedido acaba com essa explicação

_NOISE=re.compile(r'\b\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?\b|\b\d{4}-\d{2}-\d{2}\b|\b\d+(?:[.,]\d+)?\s?(?:ms|s|seg|segundos?|min)\b|0x[0-9a-fA-F]+|\bpid\s*\d+', re.I)

def validate(values):
    result={}
    for key,default in DEFAULTS.items():
        value=float(values.get(key,default))
        if not __import__('math').isfinite(value) or value<0:raise ValueError('Limites têm de ser números positivos ou zero.')
        result[key]=int(value) if key in ('seconds','tokens','tool_calls') else value
    return result

def _tidy(value):
    """Argumentos sem diferenças que não mudam nada: espaços a mais nas pontas e no meio."""
    if isinstance(value,str):return ' '.join(value.split())
    if isinstance(value,dict):return {str(k):_tidy(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [_tidy(v) for v in value]
    return value

def _blur(result):
    """Resultado sem o que muda sozinho de uma chamada para a outra: horas, datas, durações, endereços."""
    return _NOISE.sub('#',' '.join(str(result).split()))[:6000]

def _digest(*parts):
    return hashlib.sha256(json.dumps(parts,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()

def failed(result):
    return str(result).lstrip().startswith(FAILED)

def problem(result):
    """O resultado é um erro, no sentido largo? Além das recusas e falhas das ferramentas, conta o comando que acabou mal e o
    erro devolvido em JSON. Serve para decidir se vale a pena lembrar o modelo de pesquisar o erro (não entra na contagem de repetições)."""
    text=str(result).lstrip()
    return failed(text) or text.startswith(('Comando: failed','{"error"'))

def repeated_tail(text):
    """O texto acaba no mesmo bloco escrito muitas vezes de seguida? Devolve onde cortar (fica uma cópia do bloco), ou 0.
    Só conta a sério: pelo menos 1200 caracteres repetidos, seis cópias de um bloco curto ou quatro de um longo."""
    text=text or '';n=len(text)
    if n<1200:return 0
    for size in range(20,2001):
        need=6 if size<100 else 4 if size<600 else 3
        if size*need>n:
            if size>=600:break
            continue
        block=text[n-size:]
        if len(block.strip())<12:continue
        copies=1
        while n-(copies+1)*size>=0 and text[n-(copies+1)*size:n-copies*size]==block:copies+=1
        if copies>=need and copies*size>=1200:return n-(copies-1)*size
    return 0

class ExecutionLimits:
    def __init__(self,settings=None):
        self.settings=validate(settings or {});self.started=time.monotonic();self.tokens=0;self.cost=0;self.calls=0
        self.repeats={};self.nudges=0          # nudges: avisos de repetição dados neste pedido (a ajuda automática conta com eles)
        self.errors={};self.trail=[];self.names={};self.level=0;self.calm=0;self.suspended={};self.reflect=False;self.kind=''
    def add_usage(self,usage):
        self.tokens+=int(usage.get('total_tokens') or (usage.get('prompt_tokens',0)+usage.get('completion_tokens',0)))
        self.cost+=(int(usage.get('prompt_tokens') or 0)*self.settings['input_per_million']+int(usage.get('completion_tokens') or 0)*self.settings['output_per_million'])/1000000
    def _cycle(self):
        """Últimas chamadas = o mesmo bloco de 2 a 4 chamadas diferentes, três vezes de seguida? Devolve o tamanho do bloco."""
        for size in (2,3,4):
            tail=self.trail[-3*size:]
            if len(tail)==3*size and tail[:size]==tail[size:2*size]==tail[2*size:] and len(set(tail[:size]))>1:return size
        return 0
    def observe(self,call,result):
        """Regista uma chamada feita e devolve o aviso a juntar ao resultado ('' se não há repetição)."""
        self.calls+=1;name=str(call.get('name') or '');polling=name in POLLING
        key=_digest(name,_tidy(call.get('arguments')));self.names[key]=name
        found='';count=0
        # 1) a mesma chamada, com o resultado igual ou só diferente em horas e durações
        same=_digest(key,_blur(result));count=self.repeats.get(same,0)+1;self.repeats[same]=count
        if count>=(12 if polling else 3):found='same';self.repeats[same]=0
        # 2) a mesma ferramenta a falhar com o mesmo erro, com argumentos diferentes
        if failed(result):
            error=_digest(_blur(result)[:600]);times=self.errors[name][1]+1 if self.errors.get(name,('',0))[0]==error else 1;self.errors[name]=(error,times)
            if not found and not polling and times>=4:found='error';count=times;self.errors.pop(name)
        else:self.errors.pop(name,None)   # correu bem: a contagem de falhas seguidas desta ferramenta recomeça
        # 3) um ciclo de chamadas diferentes que se repete
        if not polling:self.trail=(self.trail+[key])[-24:]
        size=0 if found else self._cycle()
        if size:found='cycle'
        if not found:
            self.calm+=1
            if self.calm>=CALM:self.level=0
            return ''
        self.nudges+=1;self.level+=1;self.calm=0;self.kind=found
        if found=='cycle':
            block=[self.names.get(k,'?') for k in self.trail[-size:]];self.trail=[]
            text=NUDGE_CYCLE%(size,' → '.join(block),3)
        elif found=='error':text=NUDGE_ERROR%(name,count)
        else:text=NUDGE%count
        if self.level==2:self.reflect=True;text=text[:-1]+SECOND+']'
        elif self.level>=3 and name not in NEVER_SUSPENDED:
            self.suspended[name]=SUSPEND_ROUNDS;text=text[:-1]+SUSPENDED%(name,SUSPEND_ROUNDS)+']'
        return text
    def take_reflect(self):
        """Ao segundo aviso a app pede um ponto de situação por escrito: diz se é agora (uma vez)."""
        wanted,self.reflect=self.reflect,False
        return wanted
    def new_round(self):
        """Passou uma ronda do modelo: as suspensões ficam uma ronda mais perto do fim."""
        self.suspended={name:left-1 for name,left in self.suspended.items() if left>1}
    def refusal(self,call):
        """Texto a devolver em vez de executar, se a ferramenta estiver suspensa por repetição; '' se pode correr."""
        left=self.suspended.get(str(call.get('name') or ''))
        return REFUSAL%(call.get('name'),left) if left else ''
    def can_summarize(self):
        """Ainda há margem para uma última ronda só de texto? Sim no limite de chamadas; não nos de tempo, tokens e custo."""
        s=self.settings
        return not (s['seconds'] and time.monotonic()-self.started>=s['seconds']) and not (s['tokens'] and self.tokens>=s['tokens']) and not (s['cost'] and self.cost>=s['cost'])
    def reason(self):
        if self.settings['seconds'] and time.monotonic()-self.started>=self.settings['seconds']:return 'Limite de tempo do pedido atingido.'
        if self.settings['tokens'] and self.tokens>=self.settings['tokens']:return 'Limite de tokens do pedido atingido.'
        if self.settings['tool_calls'] and self.calls>=self.settings['tool_calls']:return 'Limite de chamadas de ferramentas atingido.'
        if self.settings['cost'] and self.cost>=self.settings['cost']:return 'Orçamento estimado do pedido atingido.'
        return ''
