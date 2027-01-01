"""0.7.99: a pesquisa sem chave tem um segundo motor.

A 01/01/2027 o DuckDuckGo passou horas a responder 202 (página de verificação) a este endereço, depois de muitas
pesquisas seguidas, e a ferramenta `pesquisar_web` ficou sem resposta. Agora, recusado ou vazio, pergunta-se ao Bing."""
import unittest
from unittest.mock import patch

import requests

import web_search

DDG = '<a class="result__a" href="https://exemplo.test/ddg">Do primeiro</a><a class="result__snippet" href="x">excerto um</a>'
BING = ('<li class="b_algo" data-id><div class="b_tpcn"><a class="tilk" href="https://www.bing.com/ck/a?x=1">ipma.pt</a></div>'
        '<h2><a target="_blank" href="https://www.bing.com/ck/a?!&amp;&amp;p=abc&amp;u=a1aHR0cHM6Ly93d3cuaXBtYS5wdC9wb3J0bw&amp;ntb=1">'
        '<strong>Tempo</strong> no Porto - IPMA</a></h2><div class="b_caption"><p class="b_lineclamp2">céu limpo, 9 graus</p></div></li>'
        '<li class="b_algo"><h2><a href="https://exemplo.test/direto">Direto</a></h2></li>'
        '<li class="b_algo"><h2><a href="https://www.bing.com/aclick?x=1">Anúncio</a></h2></li>')


class Answer:
    def __init__(self, status, text):
        self.status_code, self.text = status, text


class SecondEngine(unittest.TestCase):
    def run_search(self, first, second):
        asked = []

        def post(url, **kwargs):
            asked.append('ddg')
            if isinstance(first, Exception):
                raise first
            return first

        def get(url, **kwargs):
            asked.append('bing')
            if isinstance(second, Exception):
                raise second
            return second
        with patch('requests.post', post), patch('requests.get', get):
            return web_search.search('tempo porto'), asked

    def test_bing_page_is_read_with_the_real_addresses(self):
        self.assertEqual(web_search.parse_bing(BING), [
            dict(titulo='Tempo no Porto - IPMA', excerto='céu limpo, 9 graus', url='https://www.ipma.pt/porto'),
            dict(titulo='Direto', excerto='', url='https://exemplo.test/direto')])
        self.assertEqual(len(web_search.parse_bing(BING, 1)), 1)

    def test_first_engine_answering_leaves_the_second_alone(self):
        found, asked = self.run_search(Answer(200, DDG), Answer(200, BING))
        self.assertEqual((found[0]['url'], asked), ('https://exemplo.test/ddg', ['ddg']))

    def test_refused_first_engine_falls_back_to_the_second(self):
        for first in (Answer(202, '<form action="/anomaly.js"></form>'), Answer(200, '<html></html>'), requests.ConnectionError('x')):
            found, asked = self.run_search(first, Answer(200, BING))
            self.assertEqual((found[0]['url'], asked), ('https://www.ipma.pt/porto', ['ddg', 'bing']))

    def test_both_failing_says_the_refusal(self):
        for second in (Answer(200, '<html></html>'), requests.ConnectionError('x')):
            with self.assertRaises(RuntimeError) as error:
                self.run_search(Answer(202, 'anomaly'), second)
            self.assertIn('202', str(error.exception))

    def test_nothing_found_anywhere_is_an_empty_list_not_an_error(self):
        self.assertEqual(self.run_search(Answer(200, '<html></html>'), Answer(200, '<html></html>'))[0], [])


if __name__ == '__main__':
    unittest.main()
