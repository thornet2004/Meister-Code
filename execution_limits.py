"""Orçamentos por pedido e deteção de chamadas sem progresso."""
import hashlib,json,time

# tokens: soma de todas as rondas do pedido. Eram 200 mil; num modelo local com a janela cheia isso são quatro rondas (pedido do user, 24/11/2026: 4 milhões).
# Tempo, tokens e chamadas: 0 = SEM LIMITE, e é o valor por omissão desde a 0.7.14 (pedido do user, 03/12/2026, à terceira vez que o
# pedido parou em «Limite de chamadas de ferramentas atingido»: «não há maneira de nos livrarmos disto»). Quem quiser um teto
# (p. ex. com um modelo pago) define-o em «Processos / Git» → «Limites por pedido». O botão Parar e o aviso de repetições continuam.
DEFAULTS=dict(seconds=0,tokens=0,tool_calls=0,cost=0,input_per_million=0,output_per_million=0)
NUDGE=('\n\n[AVISO DO SISTEMA: fizeste esta mesma chamada %d vezes e o resultado foi sempre igual; repetir não muda nada. '
       'Muda de abordagem: outros argumentos, outra ferramenta ou outro caminho. Se nada resultar, pára e explica ao utilizador o que te impede de avançar.]')
def validate(values):
    result={}
    for key,default in DEFAULTS.items():
        value=float(values.get(key,default))
        if not __import__('math').isfinite(value) or value<0:raise ValueError('Limites têm de ser números positivos ou zero.')
        result[key]=int(value) if key in ('seconds','tokens','tool_calls') else value
    return result
class ExecutionLimits:
    def __init__(self,settings=None):self.settings=validate(settings or {});self.started=time.monotonic();self.tokens=0;self.cost=0;self.calls=0;self.repeats={};self.nudges=0
    def add_usage(self,usage):
        self.tokens+=int(usage.get('total_tokens') or (usage.get('prompt_tokens',0)+usage.get('completion_tokens',0)))
        self.cost+=(int(usage.get('prompt_tokens') or 0)*self.settings['input_per_million']+int(usage.get('completion_tokens') or 0)*self.settings['output_per_million'])/1000000
    def observe(self,call,result):
        self.calls+=1;signature=hashlib.sha256((json.dumps([call.get('name'),call.get('arguments')],sort_keys=True,ensure_ascii=False)+str(result)).encode()).hexdigest()
        count=self.repeats.get(signature,0)+1;self.repeats[signature]=count
        polling=call.get('name') in ('processo_resultado','agente_resultado','lsp_diagnosticos','processos_listar','agentes_tarefas')
        if count<(12 if polling else 3):return ''
        # Repetição detetada: avisa-se o modelo no próprio resultado e o pedido CONTINUA sempre (pedido do user, 03/12/2026:
        # «isso tem de continuar automático» — e, a 03/12, «isso continua a aparecer»: a paragem por repetição foi removida de vez).
        # Nunca se interrompe por repetição; o teto real é o de chamadas/tokens/tempo/custo, que termina com um ponto de situação.
        # Zera-se a contagem para voltar a avisar se continuar a repetir.
        self.nudges+=1;self.repeats[signature]=0
        return NUDGE%count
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
