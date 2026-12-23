"""Ensaio MANUAL de `window_view` (ferramenta ver_janela): lança um programa com janela, por baixo de um PowerShell como
faz o processo_iniciar, e captura-a. Não entra na suite (abre uma janela uns segundos).
    python tests/window_capture_smoke.py [pasta-para-guardar-a-captura]
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PROGRAM = ("import tkinter as tk\n"
           "root = tk.Tk(); root.title('Jogo de ensaio'); root.geometry('480x320+200+150')\n"
           "c = tk.Canvas(root, width=480, height=320, bg='#102040', highlightthickness=0); c.pack()\n"
           "c.create_rectangle(140, 100, 340, 220, fill='#e03030'); c.create_text(240, 160, text='JOGAR', fill='white', font=('Arial', 28))\n"
           "root.after(15000, root.destroy); root.mainloop()\n")


def main():
    import window_view
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    script = Path(__file__).with_name('_janela_de_ensaio.py')
    script.write_text(PROGRAM, encoding='utf-8')
    shell = subprocess.Popen(['powershell', '-NoProfile', '-Command', '& "%s" "%s"' % (sys.executable, script)], creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        rows = []
        for _ in range(60):
            rows = window_view.windows(window_view.family([shell.pid]))
            if rows:
                break
            time.sleep(0.25)
        assert rows, 'a janela nao apareceu'
        family = window_view.family([shell.pid])
        assert len(family) >= 2 and any('python' in name.lower() for name in family.values()), family
        assert rows[0]['title'] == 'Jogo de ensaio' and rows[0]['width'] >= 480, rows
        time.sleep(0.6)
        image = window_view.grab(rows[0]['hwnd'])
        if out:
            image.save(out / 'janela.png')
        colours = image.getcolors(1000000)
        red = sum(count for count, colour in colours if colour[0] > 200 and colour[1] < 80 and colour[2] < 80)
        blue = sum(count for count, colour in colours if colour == (16, 32, 64))
        assert red > 15000 and blue > 60000, (red, blue)
        assert window_view.windows(window_view.family([999999])) == [], 'um processo que nao existe nao tem janelas'
        mine = {row['pid'] for row in rows}
        assert mine <= set(family), 'so janelas da familia do processo'
        print('janela «%s» %dx%d capturada: %d pixeis vermelhos, %d azuis' % (rows[0]['title'], image.size[0], image.size[1], red, blue))
        print('TUDO OK')
        return 0
    finally:
        subprocess.run(['taskkill', '/PID', str(shell.pid), '/T', '/F'], capture_output=True)
        script.unlink(missing_ok=True)


if __name__ == '__main__':
    raise SystemExit(main())
