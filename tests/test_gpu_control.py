"""Os métodos da app que falam com o serviço de GPUs da rig (telemetria + fan + potência).

Só administradores podem; a chave nunca sai para o frontend. As chamadas HTTP são simuladas.
"""

import unittest
from unittest.mock import patch

import api_system


class Reply:
    def __init__(self, status=200, data=None):
        self.status_code, self._data, self.content = status, data, b"x"

    def json(self):
        if self._data is None:
            raise ValueError("sem JSON")
        return self._data


ADMIN = dict(admin=True, api_key="segredo", base_url="http://192.168.0.10:8080",
             rig_lan="192.168.0.10:8080")


def make():
    return api_system.SystemApi.__new__(api_system.SystemApi)


class GpuControlTests(unittest.TestCase):
    def test_refuses_non_admin(self):
        api = make()
        with patch("rig.find", return_value=dict(admin=False)), patch("config.load_config", return_value={}):
            for res in (api.rig_gpus(), api.rig_set_fan(80), api.rig_set_power(150)):
                self.assertFalse(res["ok"])
                self.assertIn("administrador", res["error"])

    def test_reads_telemetry(self):
        import requests
        api = make()
        data = dict(gpus=[dict(index=0, temp=30, fan=80, mem_usada=2000, mem_total=8192,
                               potencia=18, limite=150)],
                    fan_padrao="80", power_padrao="150", power_min=100, power_max=341)
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}), \
                patch.object(requests, "get", return_value=Reply(200, data)) as get:
            res = api.rig_gpus()
        self.assertTrue(res["ok"])
        self.assertEqual(res["power"], "150")
        self.assertEqual(res["fan"], "80")
        self.assertEqual(len(res["gpus"]), 1)
        self.assertTrue(get.call_args.args[0].endswith(":8090/gpus"), "usa a porta 8090")
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer segredo"})

    def test_set_fan_percent_auto_and_invalid(self):
        import requests
        api = make()
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}), \
                patch.object(requests, "post", return_value=Reply(200, dict(ok=True, fan=70))) as post:
            self.assertTrue(api.rig_set_fan(70)["ok"])
            self.assertEqual(post.call_args.kwargs["json"], {"percent": 70})
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}), \
                patch.object(requests, "post", return_value=Reply(200, dict(ok=True, fan="auto"))) as post:
            self.assertTrue(api.rig_set_fan("auto")["ok"])
            self.assertEqual(post.call_args.kwargs["json"], {"mode": "auto"})
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}):
            self.assertFalse(api.rig_set_fan(150)["ok"])  # fora de 0-100
            self.assertFalse(api.rig_set_fan(True)["ok"])  # bool não conta como número

    def test_set_power_posts_and_rejects_rubbish(self):
        import requests
        api = make()
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}), \
                patch.object(requests, "post", return_value=Reply(200, dict(ok=True, watts=150))) as post:
            self.assertTrue(api.rig_set_power(150)["ok"])
            self.assertEqual(post.call_args.kwargs["json"], {"watts": 150})
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}):
            self.assertFalse(api.rig_set_power("abc")["ok"])

    def test_surfaces_service_error(self):
        import requests
        api = make()
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}), \
                patch.object(requests, "post", return_value=Reply(500, dict(ok=False, erro="X caiu"))):
            res = api.rig_set_fan(80)
        self.assertFalse(res["ok"])
        self.assertIn("caiu", res["error"])

    def test_reboot_requires_admin_and_posts(self):
        import requests
        api = make()
        with patch("rig.find", return_value=dict(admin=False)), patch("config.load_config", return_value={}):
            self.assertFalse(api.rig_reboot()["ok"])
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}), \
                patch.object(requests, "post", return_value=Reply(200, dict(ok=True))) as post:
            self.assertTrue(api.rig_reboot()["ok"])
            self.assertTrue(post.call_args.args[0].endswith("/reboot"))

    def test_upload_posts_and_returns_path(self):
        import requests
        api = make()
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}), \
                patch.object(requests, "post", return_value=Reply(200, dict(ok=True, path="/home/meister/meisterllm/temp/a.rar", name="a.rar", bytes=9))) as post:
            res = api.rig_upload("a.rar", "YWJjMTIz")
        self.assertTrue(res["ok"])
        self.assertEqual(res["path"], "/home/meister/meisterllm/temp/a.rar")
        self.assertTrue(post.call_args.args[0].endswith(":8090/upload"))
        self.assertEqual(post.call_args.kwargs["json"], {"name": "a.rar", "b64": "YWJjMTIz"})

    def test_upload_rejects_empty_and_requires_admin(self):
        api = make()
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}):
            self.assertFalse(api.rig_upload("", "YWJj")["ok"])   # sem nome
            self.assertFalse(api.rig_upload("a.txt", "")["ok"])  # sem conteúdo
        with patch("rig.find", return_value=dict(admin=False)), patch("config.load_config", return_value={}):
            self.assertFalse(api.rig_upload("a.txt", "YWJj")["ok"])  # não-admin

    def test_upload_surfaces_rig_error(self):
        import requests
        api = make()
        with patch("rig.find", return_value=ADMIN), patch("config.load_config", return_value={}), \
                patch.object(requests, "post", return_value=Reply(413, dict(error="ficheiro acima do limite"))):
            res = api.rig_upload("grande.bin", "YWJj")
        self.assertFalse(res["ok"])
        self.assertIn("limite", res["error"])

    def test_rig_temp_list_and_execute_routing(self):
        api = make()
        calls = []
        api._gpu_control = lambda method, path, payload=None: (calls.append((method, path, payload)), {"ok": True})[1]
        api._rig_temp_list()
        self.assertEqual(calls[-1][:2], ("GET", "/temp/list"))
        self.assertFalse(api._rig_execute({"acao": "consultar"}, {})["ok"])   # sem id
        api._rig_execute({"acao": "consultar", "id": "abc"}, {})
        self.assertEqual(calls[-1][:2], ("GET", "/job?id=abc"))
        api._rig_execute({"acao": "parar", "id": "abc"}, {})
        self.assertEqual(calls[-1], ("POST", "/stop", {"id": "abc"}))
        api._rig_execute({"acao": "parar"}, {})   # sem id: pára TUDO
        self.assertEqual(calls[-1], ("POST", "/stop", {}))
        self.assertFalse(api._rig_execute({"acao": "correr"}, {})["ok"])       # sem programa
        self.assertFalse(api._rig_execute({"acao": "correr", "programa": "x", "argumentos": [1]}, {})["ok"])  # args não-texto

    def test_rig_execute_requires_confirmation(self):
        api = make()
        api._gpu_control = lambda *a, **k: {"ok": True, "job": "x"}
        api._ask_approval = lambda *a, **k: "deny"
        self.assertFalse(api._rig_execute({"acao": "correr", "programa": "hashcat", "argumentos": ["-m", "13000"]}, {})["ok"])
        seen = {}
        api._ask_approval = lambda *a, **k: "allow"
        api._gpu_control = lambda method, path, payload=None: (seen.update(m=method, p=path, pl=payload), {"ok": True, "job": "x"})[1]
        r = api._rig_execute({"acao": "correr", "programa": "hashcat", "argumentos": ["-m", "13000", "h.txt"], "fundo": True}, {})
        self.assertTrue(r["ok"])
        self.assertEqual(seen["p"], "/run")
        self.assertEqual(seen["pl"], {"program": "hashcat", "args": ["-m", "13000", "h.txt"], "background": True})

    def test_rig_temp_clear_requires_confirmation(self):
        api = make()
        chamou = []
        api._gpu_control = lambda method, path, payload=None: (chamou.append((method, path)), {"ok": True, "apagados": 3})[1]
        api._ask_approval = lambda *a, **k: "deny"
        self.assertFalse(api._rig_temp_clear()["ok"])
        self.assertEqual(chamou, [])  # recusado: não chama a rig
        api._ask_approval = lambda *a, **k: "allow"
        self.assertTrue(api._rig_temp_clear()["ok"])
        self.assertEqual(chamou[-1], ("POST", "/temp/clear"))

    def test_load_status(self):
        import requests
        api = make()
        with patch("rig.find", return_value=dict(enabled=False)), patch("config.load_config", return_value={}):
            self.assertIsNone(api.rig_load_status()["a_carregar"])
        prov = dict(enabled=True, api_key="k", base_url="http://192.168.0.10:8080")
        payload = dict(a_carregar=dict(nome="x", segundos=5, estimativa=100), carregados=[])
        with patch("rig.find", return_value=prov), patch("config.load_config", return_value={}), \
                patch.object(requests, "get", return_value=Reply(200, payload)) as get:
            r = api.rig_load_status()
            self.assertEqual(r["a_carregar"]["nome"], "x")
            self.assertTrue(get.call_args.args[0].endswith("/status"))
            self.assertIsNone(r["uso"], "porteiro antigo (sem «uso»): a interface esconde o indicador")
            self.assertEqual(r["modelo"], "", "sem modelo de conversa escolhido na rig: vem vazio")
        # «uso» (rig livre / em uso) passa tal como o porteiro o manda; um valor estranho não passa
        uso = dict(a_gerar=1, meus=0, ultimo_ha=3, quem=[dict(nome="Rui", modelo="m", segundos=4)])
        with patch("rig.find", return_value=prov), patch("config.load_config", return_value={}), \
                patch.object(requests, "get", return_value=Reply(200, dict(a_carregar=None, uso=uso))):
            self.assertEqual(api.rig_load_status()["uso"], uso)
        with patch("rig.find", return_value=prov), patch("config.load_config", return_value={}), \
                patch.object(requests, "get", return_value=Reply(200, dict(a_carregar=None, uso="x"))):
            self.assertIsNone(api.rig_load_status()["uso"])

    def test_load_status_reports_selected_rig_model(self):
        # Em modo rig, «modelo» diz qual o modelo de conversa escolhido (para a interface poder
        # mostrar «carregado na rig» quando ele já está em «carregados»).
        import requests
        api = make()
        prov = dict(id="rig", enabled=True, api_key="k", base_url="http://192.168.0.10:8080")
        cfg = dict(chat=dict(provider_id="rig", model_id="m1"))
        with patch("rig.find", return_value=prov), patch("config.load_config", return_value=cfg), \
                patch.object(requests, "get", return_value=Reply(200, dict(a_carregar=None, carregados=["m1"]))) as get:
            r = api.rig_load_status()
        self.assertEqual(get.call_args.kwargs["params"], {"manter": "m1"}, "a app aberta diz à rig que ainda quer este modelo")
        self.assertEqual(r["modelo"], "m1")
        self.assertEqual(r["carregados"], ["m1"])


class RigPreloadTests(unittest.TestCase):
    """rig_preload: pede ao porteiro para carregar já o modelo escolhido, sem esperar pela 1.ª pergunta."""

    PROV = dict(id="rig", enabled=True, api_key="k", base_url="http://192.168.0.10:8080/v1",
                models=[dict(id="m1", base_url="http://192.168.0.10:8080/v1")])
    CFG = dict(chat=dict(provider_id="rig", model_id="m1"))

    class _RunNow:  # corre o alvo da thread na hora, para o teste poder observar o POST
        def __init__(self, target=None, daemon=None, **k):
            self.target = target

        def start(self):
            if self.target:
                self.target()

    def test_warms_when_model_not_loaded(self):
        import requests
        api = make()
        with patch("rig.find", return_value=self.PROV), patch("config.load_config", return_value=self.CFG), \
                patch("threading.Thread", self._RunNow), \
                patch.object(requests, "get", return_value=Reply(200, dict(a_carregar=None, carregados=[]))), \
                patch.object(requests, "post", return_value=Reply(200, {})) as post:
            r = api.rig_preload()
        self.assertTrue(r["preloading"])
        self.assertEqual(r["modelo"], "m1")
        self.assertTrue(post.call_args.args[0].endswith("/v1/chat/completions"))
        self.assertEqual(post.call_args.kwargs["json"]["model"], "m1")
        self.assertEqual(post.call_args.kwargs["json"]["max_tokens"], 1)
        self.assertEqual(post.call_args.kwargs["headers"], {"Authorization": "Bearer k"})

    def test_skips_when_already_loaded(self):
        import requests
        api = make()
        with patch("rig.find", return_value=self.PROV), patch("config.load_config", return_value=self.CFG), \
                patch.object(requests, "get", return_value=Reply(200, dict(a_carregar=None, carregados=["m1"]))), \
                patch.object(requests, "post") as post:
            r = api.rig_preload()
        self.assertFalse(r["preloading"])
        self.assertTrue(r["carregado"])
        post.assert_not_called()

    def test_skips_when_another_load_is_running(self):
        import requests
        api = make()
        loading = dict(a_carregar=dict(nome="m2", segundos=3, estimativa=100), carregados=[])
        with patch("rig.find", return_value=self.PROV), patch("config.load_config", return_value=self.CFG), \
                patch.object(requests, "get", return_value=Reply(200, loading)), \
                patch.object(requests, "post") as post:
            self.assertFalse(api.rig_preload()["preloading"])
        post.assert_not_called()

    def test_startup_adopts_the_model_the_rig_has_loaded(self):
        """Pedido do user (03/12/2026): ao abrir, a app trabalha com o modelo que a rig TEM carregado; só carrega outro
        quando ele muda no seletor."""
        import requests
        prov = dict(self.PROV, models=[dict(id="m1", base_url="http://192.168.0.10:8080/v1"), dict(id="m2", base_url="http://192.168.0.10:8080/v1")])
        cfg = dict(chat=dict(provider_id="rig", model_id="m1"))
        api = make()
        with patch("rig.find", return_value=prov), patch("config.load_config", return_value=cfg), patch("config.save_config") as save, \
                patch.object(requests, "get", return_value=Reply(200, dict(a_carregar=None, carregados=["estranho", "m2"]))), \
                patch.object(requests, "post") as post:
            r = api.rig_preload()
        self.assertTrue(r["adotado"])
        self.assertEqual((r["modelo"], r["carregado"], r["preloading"]), ("m2", True, False))
        self.assertEqual(save.call_args.args[0]["chat"], dict(provider_id="rig", model_id="m2"), "o seletor passa para o modelo carregado")
        post.assert_not_called()

    def test_choosing_a_model_in_the_selector_loads_it_even_with_another_loaded(self):
        import requests
        prov = dict(self.PROV, models=[dict(id="m1", base_url="http://192.168.0.10:8080/v1"), dict(id="m2", base_url="http://192.168.0.10:8080/v1")])
        api = make()
        with patch("rig.find", return_value=prov), patch("config.load_config", return_value=dict(self.CFG)), patch("config.save_config") as save, \
                patch("threading.Thread", self._RunNow), \
                patch.object(requests, "get", return_value=Reply(200, dict(a_carregar=None, carregados=["m2"]))), \
                patch.object(requests, "post", return_value=Reply(200, {})) as post:
            r = api.rig_preload("m1")
        self.assertTrue(r["preloading"])
        self.assertEqual(post.call_args.kwargs["json"]["model"], "m1")
        save.assert_not_called()

    def test_startup_reads_the_window_the_rig_announces_now(self):
        """31/12/2026: a rig passou de 32 768 para 65 536 tokens por pedido e a app continuou a cortar pelo número
        guardado no dia em que se gravou a ligação."""
        import requests
        prov = dict(self.PROV, models=[dict(id="m1", base_url="http://192.168.0.10:8080/v1", defaults=dict(context_window=32768, temperature=0.5)),
                                       dict(id="m2", base_url="http://192.168.0.10:8080/v1", defaults=dict(context_window=8192))])
        cfg = dict(chat=dict(provider_id="rig", model_id="m1"))
        models = dict(porteiro=True, data=[dict(id="m1", context=65536, vision=True), dict(id="m2", context=8192), dict(id="novo", context=4096)])

        def get(url, **kwargs):
            return Reply(200, models if url.endswith("/v1/models") else dict(a_carregar=None, carregados=["m1"]))
        api = make()
        with patch("rig.find", return_value=prov), patch("config.load_config", return_value=cfg), patch("config.save_config") as save, \
                patch.object(requests, "get", side_effect=get), patch.object(requests, "post") as post:
            r = api.rig_preload()
            again = api.rig_preload()
        self.assertTrue(r["carregado"] and again["carregado"])
        self.assertEqual(prov["models"][0]["defaults"], dict(context_window=65536, temperature=0.5), "muda só a janela")
        self.assertIs(prov["models"][0]["accepts_images"], True)
        self.assertEqual([m["id"] for m in prov["models"]], ["m1", "m2"], "não acrescenta nem tira modelos")
        self.assertEqual(save.call_count, 1, "só grava quando alguma coisa mudou")
        post.assert_not_called()

    def test_window_stays_when_the_rig_does_not_say(self):
        import requests
        import rig
        prov = dict(models=[dict(id="m1", defaults=dict(context_window=32768))])
        for answer in (Reply(200, dict(porteiro=True, data=[dict(id="m1")])), Reply(200, dict(data=[dict(id="m1", context=9)])), Reply(500, {})):
            with patch.object(requests, "get", return_value=answer):
                self.assertFalse(rig.refresh_contexts(prov, "http://192.168.0.10:8080", "k"))
        with patch.object(requests, "get", return_value=Reply(401, {})):
            self.assertFalse(rig.refresh_contexts(prov, "http://192.168.0.10:8080", "k"), "chave recusada: fica como estava")
        self.assertEqual(prov["models"][0]["defaults"]["context_window"], 32768)

    def test_skips_in_online_mode(self):
        api = make()
        with patch("rig.find", return_value=dict(enabled=False)), patch("config.load_config", return_value={}):
            self.assertFalse(api.rig_preload()["preloading"])


if __name__ == "__main__":
    unittest.main()
