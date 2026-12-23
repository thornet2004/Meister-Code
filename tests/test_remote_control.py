"""Acesso remoto (``remote_control.py``): servidor HTTP verdadeiro em 127.0.0.1, com uma ``Api`` de faz-de-conta.

O ensaio com a ``Api`` verdadeira, a janela e um modelo de ensaio está em ``tests/ui_live_smoke.py``;
a página do telemóvel é ensaiada por ``tests/remote-control-ui.cjs``.
"""
import base64
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

import remote_control
from remote_control_fake import build

HEADERS = {'X-MeisterCode': '1', 'Content-Type': 'application/json'}


class Base(unittest.TestCase):
    def setUp(self):
        self.api, self.remote = build()
        info = self.remote.start(0, '127.0.0.1')
        self.base = 'http://127.0.0.1:%d' % info['port']
        self.addCleanup(self.remote.stop)

    def post(self, session, path, body, headers=HEADERS):
        return session.post(self.base + path, data=json.dumps(body), headers=headers, timeout=10)

    def paired(self):
        session = requests.Session()
        reply = self.post(session, '/api/pair', dict(code=self.remote.code))
        self.assertEqual((reply.status_code, reply.json()), (200, dict(ok=True)))
        return session

    def events(self, session, after=0, until=None, timeout=10):
        seen, deadline = [], time.time() + timeout
        while time.time() < deadline:
            data = session.get(self.base + '/api/events?after=%d' % after, timeout=40).json()
            seen += data['events']
            after = data['last']
            if until and any(event['kind'] == until for event in seen):
                break
        return seen


class PairingTests(Base):
    def test_off_until_started_then_remembered_across_restart(self):
        _api, idle = build()
        self.assertEqual((idle.status()['running'], idle.status()['code'], idle.status()['urls']), (False, '', []))
        session = self.paired()
        self.assertEqual(session.get(self.base + '/api/state', timeout=10).status_code, 200)
        self.remote.stop()
        self.assertEqual(len(self.remote.status()['devices']), 1, 'desligar fecha a porta mas não esquece o telemóvel')
        try:  # a porta fechou; uma ligação que tivesse ficado aberta só responde «desligado»
            self.assertEqual(session.get(self.base + '/api/state', timeout=3).status_code, 503)
        except requests.ConnectionError:
            pass
        with self.assertRaises(requests.ConnectionError):
            requests.get(self.base + '/api/state', timeout=3)
        again = self.remote.start(0, '127.0.0.1')
        self.assertNotEqual(again['code'], '')
        self.assertEqual(requests.get('http://127.0.0.1:%d/api/state' % again['port'], cookies=session.cookies, timeout=10).status_code, 200, 'o dispositivo lembrado volta a entrar sem código')

    def test_devices_survive_a_new_process(self):
        store = Path(tempfile.mkdtemp()) / 'remote_devices.json'
        _api_a, remote_a = build(store_path=store)
        info = remote_a.start(0, '127.0.0.1')
        base = 'http://127.0.0.1:%d' % info['port']
        session = requests.Session()
        self.assertEqual(session.post(base + '/api/pair', data=json.dumps(dict(code=remote_a.code)), headers=HEADERS, timeout=10).status_code, 200)
        remote_a.stop()
        _api_b, remote_b = build(store_path=store)  # a app fecha e volta a abrir: lê o disco
        info_b = remote_b.start(0, '127.0.0.1')
        self.addCleanup(remote_b.stop)
        self.assertEqual(len(remote_b.status()['devices']), 1, 'a instância nova leu o dispositivo do disco')
        got = requests.get('http://127.0.0.1:%d/api/state' % info_b['port'], cookies=session.cookies, timeout=10)
        self.assertEqual(got.status_code, 200, 'o cookie antigo continua a valer depois de reiniciar a app')

    def test_forget_devices_requires_pairing_again(self):
        session = self.paired()
        self.assertEqual(session.get(self.base + '/api/state', timeout=10).status_code, 200)
        self.remote.forget_devices()
        self.assertEqual(self.remote.status()['devices'], [])
        self.assertEqual(session.get(self.base + '/api/state', timeout=10).status_code, 401, 'depois de esquecer, pede o código outra vez')

    def test_cookie_lasts_a_year(self):
        raw = self.post(requests.Session(), '/api/pair', dict(code=self.remote.code)).headers['Set-Cookie']
        self.assertIn('Max-Age=%d' % remote_control.TOKEN_TTL, raw)
        self.assertIn('HttpOnly', raw)
        self.assertIn('SameSite=Strict', raw)

    def test_everything_but_the_page_needs_a_paired_device(self):
        anonymous = requests.Session()
        page = anonymous.get(self.base + '/', timeout=10)
        self.assertEqual(page.status_code, 200)
        self.assertIn('Emparelhar este dispositivo', page.text)
        self.assertNotIn(self.remote.code, page.text)
        self.assertIn("script-src 'self'", page.headers['Content-Security-Policy'])
        self.assertEqual((page.headers['X-Frame-Options'], page.headers['Cache-Control']), ('DENY', 'no-store'))
        self.assertEqual(anonymous.get(self.base + '/app.js', timeout=10).status_code, 200)
        for path in ('/api/state', '/api/conversation', '/api/events?after=0'):
            reply = anonymous.get(self.base + path, timeout=10)
            self.assertEqual((reply.status_code, reply.json().get('pair')), (401, True), path)
        for path in ('/api/chat', '/api/select', '/api/new', '/api/stop', '/api/approval'):
            self.assertEqual(self.post(anonymous, path, dict(text='olá')).status_code, 401, path)
        self.assertEqual(self.api.conversations['c1'][-1]['role'], 'assistant', 'nada chegou à app')
        forged = requests.get(self.base + '/api/state', cookies={remote_control.COOKIE: 'adivinhado'}, timeout=10)
        self.assertEqual(forged.status_code, 401)

    def test_code_is_single_use_and_wrong_codes_lock_pairing(self):
        first = self.remote.code
        self.assertRegex(first, r'^[A-Z2-9]{4}-[A-Z2-9]{4}$')
        session = requests.Session()
        self.assertEqual(self.post(session, '/api/pair', dict(code=first.lower().replace('-', ' '))).status_code, 200, 'aceita minúsculas e sem hífen')
        cookie = session.cookies.get_dict()[remote_control.COOKIE]
        self.assertGreaterEqual(len(cookie), 40)
        raw = self.post(requests.Session(), '/api/pair', dict(code=self.remote.code)).headers['Set-Cookie']
        self.assertIn('HttpOnly', raw)
        self.assertIn('SameSite=Strict', raw)
        self.assertNotEqual(self.remote.code, first)
        self.assertEqual(self.post(requests.Session(), '/api/pair', dict(code=first)).status_code, 403, 'o código usado já não serve')
        self.assertEqual(len(self.remote.status()['devices']), 2)
        self.assertTrue(any('remoteControlChanged' in script for script in self.api.scripts), 'a janela da app é avisada de cada dispositivo')
        before = self.remote.code
        for _ in range(remote_control.MAX_FAILURES - 1):  # já houve uma falha acima
            self.assertEqual(self.post(requests.Session(), '/api/pair', dict(code='AAAA-AAAA')).json()['error'], 'Código errado.')
        self.assertNotEqual(self.remote.code, before, 'depois de cinco erros o código muda')
        locked = self.post(requests.Session(), '/api/pair', dict(code=self.remote.code))
        self.assertEqual(locked.status_code, 403)
        self.assertIn('Demasiadas tentativas', locked.json()['error'])
        self.assertGreater(self.remote.status()['locked'], 0)
        self.assertEqual(session.get(self.base + '/api/state', timeout=10).status_code, 200, 'quem já estava emparelhado continua')
        with patch.object(remote_control.time, 'time', return_value=time.time() + remote_control.LOCK_SECONDS + 1):
            self.assertEqual(self.post(requests.Session(), '/api/pair', dict(code=self.remote.code)).status_code, 200)

    def test_device_limit(self):
        for _ in range(remote_control.MAX_SESSIONS):
            self.paired()
        refused = self.post(requests.Session(), '/api/pair', dict(code=self.remote.code))
        self.assertEqual(refused.status_code, 403)
        self.assertIn('dispositivos', refused.json()['error'])

    def test_requests_from_other_pages_are_refused(self):
        session = self.paired()
        cases = dict(sem_cabecalho={'Content-Type': 'application/json'}, formulario={'X-MeisterCode': '1', 'Content-Type': 'text/plain'},
                     outra_origem=dict(HEADERS, Origin='http://evil.example'))
        for label, headers in cases.items():
            self.assertEqual(self.post(session, '/api/chat', dict(text='apaga tudo'), headers).status_code, 403, label)
        self.assertEqual(self.post(session, '/api/chat', dict(text='olá'), dict(HEADERS, Origin=self.base)).status_code, 200, 'a própria página pode')
        self.assertEqual(session.post(self.base + '/api/chat', data='{não é json', headers=HEADERS, timeout=10).status_code, 400)
        self.assertEqual(session.post(self.base + '/api/chat', data='[1]', headers=HEADERS, timeout=10).status_code, 400)
        before = len(self.api.conversations['c1'])
        try:  # recusado sem ler o corpo: o cliente vê 413 ou a ligação cortada a meio do envio
            self.assertEqual(requests.post(self.base + '/api/stop', data='x' * (remote_control.MAX_BODY + 1), headers=HEADERS, cookies=session.cookies, timeout=10).status_code, 413)
        except requests.ConnectionError:
            pass
        time.sleep(0.3)
        self.assertEqual(len(self.api.conversations['c1']), before, 'o pedido recusado não chegou à app')


class RemoteUseTests(Base):
    def test_only_the_listed_addresses_exist_and_nothing_private_leaves(self):
        session = self.paired()
        for path in ('/api/get_state', '/api/terminal_run', '/api/add_provider', '/web/app.js', '/../app.py', '/remote_control.py'):
            self.assertEqual(session.get(self.base + path, timeout=10).status_code, 404, path)
            self.assertEqual(self.post(session, path, {}).status_code, 404, path)
        state = session.get(self.base + '/api/state', timeout=10).json()
        self.assertEqual(sorted(state), ['active_conversation_id', 'active_project_id', 'app_version', 'approval', 'busy', 'conversations', 'last', 'ok', 'projects', 'stream'])
        self.assertEqual(state['projects'], [dict(id='p1', name='Projeto Um')], 'sem caminhos do disco')
        conversation = session.get(self.base + '/api/conversation', timeout=10).json()
        text = json.dumps(dict(state=state, conversation=conversation))
        for private in ('sk-nao-pode-sair', 'C:/Users/alguem', 'segredo'):
            self.assertNotIn(private, text)
        self.assertEqual(conversation['messages'][1], dict(role='assistant', text='Olá! <b>não é HTML</b>', steps=[dict(title='ler_ficheiro', ok=True)], media=['image'], files=[], error=False, created_at='', images=[]))

    def test_chat_streams_and_the_desktop_window_is_told(self):
        session = self.paired()
        self.assertEqual(self.post(session, '/api/chat', dict(text='  ')).json()['ok'], False)
        self.assertEqual(self.post(session, '/api/chat', dict(text='x' * (remote_control.MAX_TEXT + 1))).json()['ok'], False)
        self.assertEqual(self.post(session, '/api/chat', dict(text='conta-me uma coisa')).json(), dict(ok=True))
        events = self.events(session, until='done')
        self.assertEqual([event['kind'] for event in events], ['busy', 'stream_start', 'stream', 'stream', 'stream_end', 'done'])
        self.assertEqual(''.join(event['data'] for event in events if event['kind'] == 'stream'), 'Resposta a: conta-me uma coisa')
        self.assertEqual(events[-1]['data'], '')
        self.assertEqual([event['seq'] for event in events], list(range(events[0]['seq'], events[0]['seq'] + 6)))
        last = session.get(self.base + '/api/conversation', timeout=10).json()['messages'][-2:]
        self.assertEqual([(m['role'], m['text']) for m in last], [('user', 'conta-me uma coisa'), ('assistant', 'Resposta a: conta-me uma coisa')])
        scripts = [script for script in self.api.scripts if 'remoteConversationChanged' in script]
        self.assertEqual(len(scripts), 2, 'a janela mostra a mensagem do telemóvel e recarrega no fim')
        self.assertIn('"conta-me uma coisa"', scripts[0])
        self.assertEqual((self.remote.busy, self.remote.stream), (False, ''))
        self.post(session, '/api/chat', dict(text='isto falha'))
        self.assertEqual(self.events(session, after=events[-1]['seq'], until='done')[-1]['data'], 'O provedor recusou.')

    def test_photos_and_files_from_the_phone_reach_the_app_as_attachments(self):
        session = self.paired()
        photo = base64.b64encode(b'\x89PNG fingida').decode()
        self.assertEqual(self.post(session, '/api/chat', dict(text='', files=[dict(name='ecra.png', mime='image/PNG', b64=photo)])).json(), dict(ok=True))
        self.events(session, until='done')
        self.assertEqual(self.api.received, [dict(name='ecra.png', mime='image/png', b64=photo)])
        last = session.get(self.base + '/api/conversation', timeout=10).json()['messages'][-2]
        self.assertEqual((last['role'], last['text'], last['files']), ('user', '', ['ecra.png']))
        self.assertIn('"anexo"', [script for script in self.api.scripts if 'remoteConversationChanged' in script][0])

    def test_attachments_are_checked_before_anything_is_sent_to_the_model(self):
        session = self.paired()
        good = dict(name='a.txt', mime='text/plain', b64=base64.b64encode(b'ola').decode())
        refused = [
            [good] * (remote_control.MAX_FILES + 1),
            'isto não é uma lista',
            ['nem isto um anexo'],
            [dict(good, name='')],
            [dict(good, name='n' * 201)],
            [dict(good, mime=7)],
            [dict(good, b64='não é base64!!')],
            [dict(good, b64='')],
            [dict(good, b64=base64.b64encode(b'').decode())],
        ]
        for files in refused:
            answer = self.post(session, '/api/chat', dict(text='olha', files=files)).json()
            self.assertEqual(answer['ok'], False, files if len(str(files)) < 200 else 'demasiados')
        with patch.object(remote_control, 'MAX_FILE_BYTES', 4):
            self.assertIn('demasiado grandes', self.post(session, '/api/chat', dict(text='olha', files=[dict(good, b64=base64.b64encode(b'12345').decode())])).json()['error'])
        with patch.object(remote_control, 'MAX_FILES_BYTES', 5):
            self.assertIn('demasiado grandes', self.post(session, '/api/chat', dict(text='olha', files=[good, good])).json()['error'])
        self.assertEqual((self.api.received, self.remote.busy), ([], False), 'nada chegou à app')

    def test_big_bodies_only_for_a_paired_device_talking(self):
        big = json.dumps(dict(text='x', files=[dict(name='a.bin', mime='', b64='A' * (remote_control.MAX_BODY + 1024))]))
        stranger = requests.post(self.base + '/api/chat', data=big, headers=HEADERS, timeout=10)
        self.assertEqual(stranger.status_code, 413, 'quem não emparelhou fica no limite pequeno')
        session = self.paired()
        self.assertEqual(session.post(self.base + '/api/select', data=big, headers=HEADERS, timeout=10).status_code, 413, 'só o pedido de conversa leva anexos')
        self.assertEqual(session.post(self.base + '/api/chat', data=big, headers=HEADERS, timeout=10).json(), dict(ok=True))
        self.events(session, until='done')
        self.assertEqual(self.api.received[0]['name'], 'a.bin')
        self.api.received = []
        with patch.object(remote_control, 'MAX_UPLOAD_BODY', remote_control.MAX_BODY):
            try:  # acima do teto dos anexos o servidor corta sem ler: o cliente vê 413 ou a ligação cortada a meio do envio
                self.assertEqual(session.post(self.base + '/api/chat', data=big, headers=HEADERS, timeout=10).status_code, 413)
            except requests.ConnectionError:
                pass
        self.assertEqual((self.api.received, self.remote.busy), ([], False), 'nada chegou à app')

    def pictures(self):
        """Uma conversa com uma foto grande com EXIF, um PNG com transparência, um falso .png e um ficheiro que não é imagem."""
        from PIL import Image
        folder = Path(tempfile.mkdtemp())
        exif = Image.Exif()
        exif[0x010E] = 'segredo-no-exif'
        Image.new('RGB', (4000, 1000), (200, 30, 30)).save(folder / 'foto.jpg', exif=exif)
        Image.new('RGBA', (64, 64), (0, 0, 0, 0)).save(folder / 'icone.png')
        (folder / 'falso.png').write_text('chave=sk-nao-pode-sair', encoding='utf-8')
        (folder / 'notas.txt').write_text('privado', encoding='utf-8')
        media = [dict(path=str(folder / name), type='image') for name in ('foto.jpg', 'icone.png', 'falso.png', 'notas.txt', 'nao-existe.png')]
        self.api.conversations['c1'].append(dict(role='assistant', text='vê', media=media + [dict(path=str(folder / 'foto.jpg'), type='video')], files=[], steps=[]))
        return folder

    def test_conversation_images_reach_the_phone_as_reduced_copies(self):
        from PIL import Image
        self.pictures()
        session = self.paired()
        message = session.get(self.base + '/api/conversation', timeout=10).json()['messages'][-1]
        self.assertEqual(len(message['images']), 3, 'só o que tem extensão de imagem e existe no disco')
        self.assertEqual(message['media'], ['image'] * 5 + ['video'])
        self.assertNotIn('foto.jpg', json.dumps(message), 'nem o nome nem o caminho do ficheiro saem')
        photo, icon, fake = [session.get(self.base + '/api/media?id=' + ident, timeout=10) for ident in message['images']]
        self.assertEqual((photo.status_code, photo.headers['Content-Type'], icon.status_code, icon.headers['Content-Type']), (200, 'image/jpeg', 200, 'image/png'))
        with Image.open(io.BytesIO(photo.content)) as small:
            self.assertEqual((small.size, dict(small.getexif())), ((remote_control.PREVIEW_SIDE, remote_control.PREVIEW_SIDE // 4), {}), 'reduzida e sem metadados')
        self.assertNotIn(b'segredo-no-exif', photo.content)
        self.assertEqual(fake.status_code, 404, 'um ficheiro que não é mesmo imagem não sai, tenha a extensão que tiver')
        self.assertNotIn('sk-nao-pode-sair', fake.text)
        self.assertEqual(session.get(self.base + '/api/media?id=' + message['images'][0], timeout=10).content, photo.content, 'a segunda vez vem da memória')

    def test_images_only_for_paired_devices_and_only_from_the_conversation_on_screen(self):
        self.pictures()
        session = self.paired()
        ident = session.get(self.base + '/api/conversation', timeout=10).json()['messages'][-1]['images'][0]
        self.assertEqual(requests.get(self.base + '/api/media?id=' + ident, timeout=10).status_code, 401, 'sem emparelhar não há imagens')
        for wrong in ('', 'x' * 32, '../../foto.jpg', ident[:-1], ident.upper() + 'G'):
            self.assertEqual(session.get(self.base + '/api/media?id=' + wrong, timeout=10).status_code, 404, wrong)
        self.assertEqual(session.get(self.base + '/api/media', timeout=10).status_code, 404)
        # mudar de conversa: os identificadores da anterior deixam de valer
        self.assertTrue(self.post(session, '/api/select', dict(kind='conversation', id='c2')).json()['ok'])
        session.get(self.base + '/api/conversation', timeout=10)
        self.assertEqual(session.get(self.base + '/api/media?id=' + ident, timeout=10).status_code, 404)
        # e outro arranque do servidor dá identificadores diferentes para o mesmo ficheiro
        _api, other = build()
        self.assertNotEqual(other.media_salt, self.remote.media_salt)

    def test_one_answer_at_a_time_and_stop(self):
        self.api.delay = 0.6
        session = self.paired()
        self.assertTrue(self.post(session, '/api/chat', dict(text='demora')).json()['ok'])
        self.assertIn('em curso', self.post(session, '/api/chat', dict(text='outra')).json()['error'])
        self.assertIn('Espera', self.post(session, '/api/select', dict(kind='conversation', id='c2')).json()['error'])
        self.assertIn('Espera', self.post(session, '/api/new', {}).json()['error'])
        self.assertTrue(session.get(self.base + '/api/state', timeout=10).json()['busy'])
        self.assertEqual(self.post(session, '/api/stop', {}).json(), dict(ok=True))
        self.events(session, until='done')
        self.assertEqual(self.api.conversations['c1'][-1]['text'], '[interrompido]')

    def test_approval_card_can_be_answered_from_the_phone(self):
        session = self.paired()
        self.post(session, '/api/chat', dict(text='corre um comando'))
        events = self.events(session, until='approval')
        card = next(event['data'] for event in events if event['kind'] == 'approval')
        self.assertEqual((card['id'], card['category'], card['detail']), ('a1', 'dangerous', 'Remove-Item -Recurse C:\\tudo'))
        self.assertEqual(session.get(self.base + '/api/state', timeout=10).json()['approval']['id'], 'a1', 'quem se liga a meio vê o cartão')
        for bad in (dict(id='a1', decision='session'), dict(id='outro', decision='allow'), dict(id=5, decision='allow'), {}):
            self.assertFalse(self.post(session, '/api/approval', bad).json()['ok'], bad)
        self.assertEqual(self.post(session, '/api/approval', dict(id='a1', decision='deny')).json(), dict(ok=True))
        rest = self.events(session, after=events[-1]['seq'], until='done')
        self.assertIn('approval_done', [event['kind'] for event in rest])
        self.assertEqual(self.api.conversations['c1'][-1]['text'], 'Comando recusado.')
        self.assertIsNone(self.remote.approval)
        self.assertFalse(self.post(session, '/api/approval', dict(id='a1', decision='allow')).json()['ok'], 'um cartão já respondido não se responde outra vez')

    def test_switching_and_messages_typed_on_the_desktop(self):
        session = self.paired()
        self.assertEqual(self.post(session, '/api/select', dict(kind='conversation', id='c2')).json(), dict(ok=True))
        self.assertEqual((self.api.active, session.get(self.base + '/api/conversation', timeout=10).json()['messages']), ('c2', []))
        self.assertEqual(self.post(session, '/api/select', dict(kind='project', id='p1')).json(), dict(ok=True))
        self.assertEqual(session.get(self.base + '/api/state', timeout=10).json()['active_project_id'], 'p1')
        for bad in (dict(kind='conversation', id='nao-existe'), dict(kind='ficheiro', id='c1'), dict(kind='conversation', id=''), dict(kind='conversation')):
            self.assertFalse(self.post(session, '/api/select', bad).json()['ok'], bad)
        self.assertEqual(self.post(session, '/api/new', {}).json(), dict(ok=True))
        self.assertEqual(self.api.active, 'c3')
        start = self.remote.hub.sequence
        # uma mensagem escrita na janela da app: o telemóvel é avisado do princípio e do fim
        self.remote.turn_started()
        self.assertTrue(session.get(self.base + '/api/state', timeout=10).json()['busy'])
        self.assertIn('em curso', self.post(session, '/api/chat', dict(text='ao mesmo tempo')).json()['error'])
        self.remote.stream_start()
        self.remote.stream_text('da janela')
        self.assertEqual(session.get(self.base + '/api/state', timeout=10).json()['stream'], 'da janela')
        self.remote.stream_end()
        self.remote.turn_finished()
        self.assertEqual([event['kind'] for event in self.events(session, after=start, until='done')], ['busy', 'stream_start', 'stream', 'stream_end', 'done'])

    def test_a_device_that_fell_behind_is_told_to_reload(self):
        with patch.object(remote_control, 'EVENT_LIMIT', 5):
            session = self.paired()
            for index in range(12):
                self.remote.hub.publish('stream', str(index))
            data = session.get(self.base + '/api/events?after=2', timeout=10).json()
            self.assertTrue(data['reload'])
            self.assertEqual(len(data['events']), 5)
            self.assertFalse(session.get(self.base + '/api/events?after=%d' % (data['last'] - 1), timeout=10).json()['reload'])
            self.assertEqual(session.get(self.base + '/api/events?after=lixo', timeout=10).json()['ok'], True)

    def test_addresses_never_offer_loopback(self):
        with patch.object(remote_control.socket, 'getaddrinfo', return_value=[(2, 1, 6, '', ('127.0.0.1', 0)), (2, 1, 6, '', ('192.168.1.20', 0)), (2, 1, 6, '', ('10.8.0.2', 0)), (2, 1, 6, '', ('169.254.3.4', 0))]):
            urls = remote_control.addresses(8765)
        self.assertIn('http://192.168.1.20:8765/', urls)
        self.assertIn('http://10.8.0.2:8765/', urls, 'o endereço da VPN também aparece')
        self.assertFalse(any('127.' in url or '169.254.' in url for url in urls))


if __name__ == '__main__':
    unittest.main()
