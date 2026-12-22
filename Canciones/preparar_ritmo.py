"""Prepara las canciones de 40 s de Ritmo corporal y Disociación rítmica.

Uso:  python preparar_ritmo.py            (procesa todas)
      python preparar_ritmo.py juego jazz (solo esas; las demás conservan sus datos)

Por cada canción de LISTA:
1. Busca el pulso real del tramo elegido, siguiendo los cambios pequeños de velocidad.
2. Corta 40 s empezando justo antes de un primer tiempo -> ritmo_<id>.m4a
3. Guarda pulso, desfase, mapa de pulsos (si la banda acelera o frena) y fuerza de cada medio tiempo.
Al final escribe canciones_ritmo.json y copia esos datos dentro de ../soroban-interactivo.html,
entre las marcas /*CANCIONES*/ y /*FIN CANCIONES*/.

Para agregar una canción: una línea nueva en LISTA (archivo, título, segundo de inicio y pulso aproximado).
Opening.mp3 (Diesel simulator) no está porque no tiene un pulso estable.
"""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
import numpy as np
import soundfile as sf
import imageio_ffmpeg
from scipy.signal import stft

HERE = os.path.dirname(os.path.abspath(__file__))
FF = imageio_ffmpeg.get_ffmpeg_exe()
STK, DSL = os.path.join(HERE, '..', 'Soundtrack'), os.path.join(HERE, '..', '..', 'Diesel simulator')
DUR, PRE = 40.0, 0.25  # duración y silencio musical antes del primer tiempo
# id, archivo, título, estilo, inicio aproximado (s), pulso aproximado, velocidades que ofrece Disociación (× pulso)
LISTA = [
    ('juego', (STK, 'arpmedia-game-game-music-577822.mp3'), 'Música de videojuego', 'Videojuego', 20, 126, [.5, 1]),
    ('retro', (STK, 'arpmedia-retro-arcade-game-music-577821.mp3'), 'Retro arcade', 'Videojuego', 72, 107, [.5, 1]),
    ('esperanza', (STK, 'melatronic-time-of-hopes-516372.mp3'), 'Time of Hopes', 'Electrónica', 40, 122.75, [.5, 1]),
    ('fantasia', (STK, 'the_mountain-fantasy-ambient-138192.mp3'), 'Fantasía', 'Ambiente', 84, 57, [1]),
    ('salsa_caliente', (DSL, 'alex-morgan-latin-salsa-caliente-537472.mp3'), 'Salsa caliente', 'Salsa', 160, 92.25, [1, 2]),
    ('salsa_vieja', (DSL, 'vjgalaxy-old-school-salsa-04-499573.mp3'), 'Salsa de la vieja escuela', 'Salsa', 80, 96, [1, 2]),
    ('jazz', (DSL, 'lnplusmusic-jazz-jazz-music-649034.mp3'), 'Jazz', 'Jazz', 22, 100, [.5, 1]),
    ('jazz_alegre', (DSL, 'studiokolomna-jazz-upbeat-632668.mp3'), 'Jazz alegre', 'Jazz', 20, 85, [1, 2]),
    ('bebop', (DSL, 'aurec-bebop-597721.mp3'), 'Bebop', 'Jazz', 60, 72.8, [1, 2]),
    ('bebop_estudio', (DSL, 'alex-morgan-bebop-jazz-study-session-552785.mp3'), 'Bebop de estudio', 'Jazz', 100, 124, [.5, 1]),
    ('corazon', (DSL, 'electroanimals-mechanical-heart-596449.mp3'), 'Corazón mecánico', 'Electrónica', 14, 70, [1, 2]),
    ('industrial', (DSL, 'welc0mei0-190501-dark-industrial-ambient-mechanical-electronica-155502.mp3'), 'Industrial', 'Electrónica', 112, 93, [.5, 1]),
    ('mi_cancion', (HERE, 'videoplayback.m4a'), 'Mi canción (coro)', 'Tu canción', 89, 128, [.5, 1]),
]
# Correcciones revisadas una por una con el perfil de bombo, bajo, platillos y acordes de cada compás.
# MEDIO: True = correr medio pulso, False = no correrlo.
#   salsas: el bajo del tumbao cae en «2 y» y 4, y el golpe de la conga en 2 -> el 1 está medio pulso después
#   mi_cancion: la profesora avisó (29 sep 2026) que sin esto los gestos van a contratiempo
MEDIO = {'retro': False, 'salsa_caliente': True, 'salsa_vieja': True, 'bebop_estudio': True, 'mi_cancion': True}
# PRIMERO: segundo exacto del archivo original donde está el primer tiempo (en salsa, donde empieza el lado de 3 de la clave)
PRIMERO = {'retro': 71.80, 'salsa_caliente': 160.21, 'salsa_vieja': 81.22}
SR, HOP = 22050, 110  # análisis cada 5 ms


def flux(y):
    f, t, Z = stft(y, SR, nperseg=1024, noverlap=1024 - HOP, boundary=None)
    M = np.log1p(200 * np.abs(Z)).astype(np.float32)
    d = np.maximum(0, M[:, 2:] - M[:, :-2])
    z = lambda x: (x - x.mean()) / (x.std() + 1e-9)
    sm = lambda x: np.convolve(x, np.hanning(9) / np.hanning(9).sum(), 'same')
    # Croma por cuadro: sirve para oír los cambios de acorde (suelen caer en el primer tiempo)
    ok = (f > 100) & (f < 2000)
    pc = np.round(12 * np.log2(f[ok] / 440)).astype(int) % 12
    C = np.stack([M[ok][pc == k].sum(0) for k in range(12)])
    return t[1:-1], sm(z(d.sum(0))), sm(z(d[f < 150].sum(0))), C[:, 1:-1]


def fold(e, t0, spb, a, b):
    """Energía media en los pulsos entre a y b segundos, para varias fases"""
    k = np.arange(np.ceil((a - t0) / spb), np.floor((b - t0) / spb) + 1)
    ph = np.arange(-0.5, 0.5, 0.01) * spb
    v = e(t0 + ph[:, None] + k[None] * spb).mean(1)
    return ph, v


def one(item):
    sid, (d, f), title, style, start, bpm0, sp = item
    src = os.path.join(d, f)
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, 'a.wav')
        lead = 4.0
        subprocess.run([FF, '-y', '-loglevel', 'error', '-ss', str(start - lead), '-t', str(DUR + lead + 5), '-i', src, '-ac', '1', '-ar', str(SR), wav], check=True)
        y, _ = sf.read(wav)
        t, e, l, C = flux(y.astype(np.float32))
        E = lambda x: np.interp(x, t, e)
        L = lambda x: np.interp(x, t, l)
        T = t[-1]
        # 1. Pulso medio y fase
        best = None
        for bpm in np.arange(bpm0 * .98, bpm0 * 1.02, bpm0 * .0005):
            spb = 60 / bpm
            ph, v = fold(E, spb, spb, 1, T - 1)
            i = v.argmax()
            if best is None or v[i] > best[0]:
                best = (v[i], spb, spb + ph[i])
        q, spb, t0 = best
        # 2. Sigue los cambios de velocidad: el mejor camino de fases (Viterbi) sin saltos de una subdivisión a otra
        cs = np.arange(2.5, T - 2.5, 0.5)
        obs = np.array([fold(E, t0, spb, c - 2.5, c + 2.5)[1] for c in cs])  # 100 fases por ventana
        G = obs.shape[1]
        step = np.arange(-3, 4)  # hasta 3 % de pulso cada medio segundo
        cost, back = obs[0].copy(), []
        for o in obs[1:]:
            opt = np.stack([np.roll(cost, s_) - .08 * s_ ** 2 for s_ in step])
            back.append(opt.argmax(0)); cost = opt.max(0) + o
        i = int(cost.argmax()); path = [0.0]
        for bk in back[::-1]:
            s_ = step[bk[i]]; path.append(path[-1] - s_); i = (i - s_) % G
        dev = (np.array(path[::-1]) + 0.0)
        dev = (dev - dev[0] + (i - G // 2)) / G * spb
        dev = np.convolve(np.pad(dev, 5, 'edge'), np.hanning(13)[1:-1] / np.hanning(13).sum(), 'valid')
        A = np.polyfit(cs, dev, 1)
        resid = np.abs(dev - np.polyval(A, cs)).max()
        beat = lambda k: t0 + k * spb + np.interp(t0 + k * spb, cs, dev)
        # ¿Pulso o contratiempo? Con platillos fuertes la energía total engaña: deciden los graves (bombo y bajo)
        k0 = np.arange(1, int((T - t0) / spb) - 1)
        sub = [(float(L(beat(k0 + h)).mean()), float(E(beat(k0 + h)).mean())) for h in (0, .25, .5, .75)]
        half = MEDIO.get(sid, sub[2][0] > sub[0][0] + .35)
        ks = np.arange(0, int((T - t0) / spb)) + (.5 if half else 0)
        B = beat(ks)
        # 3. Primer tiempo del compás (de 4): bajo + cambio de acorde
        def chroma(a, b):
            m = (t >= a) & (t < b)
            x = C[:, m].mean(1)
            x = x - x.mean()
            return x / (np.linalg.norm(x) + 1e-9)
        nov = np.array([0.0] + [1 - float(chroma(B[i - 1], B[i]) @ chroma(B[i], B[i + 1])) for i in range(1, len(B) - 1)] + [0.0])
        z = lambda x: (x - x.mean()) / (x.std() + 1e-9)
        nz, lz, ez = z(nov), z(L(B)), z(E(B))
        sc4 = [float(np.mean(nz[p::4]) + .7 * np.mean(lz[p::4]) + .2 * np.mean(ez[p::4])) for p in range(4)]
        # Primer tiempo más cercano al inicio pedido
        cand = [i for i in range(len(B)) if i % 4 == int(np.argmax(sc4))]
        i0 = min(cand, key=lambda i: abs(B[i] - lead))
        if sid in PRIMERO:
            i0 = int(np.abs(B - (PRIMERO[sid] - start + lead)).argmin())
        # En salsa, un compás de 4 pulsos es una clave entera: ¿en qué pulso empieza el lado de 3?
        s16 = np.array([[E(B[i] + (B[i + 1] - B[i]) * j / 4) for j in range(4)] for i in range(i0, len(B) - 1)])
        n = len(s16) // 4 * 4
        prof = s16[:n].reshape(-1, 16).mean(0)
        clv = np.zeros(16); clv[[0, 3, 6, 10, 12]] = 1
        clave = [round(float(np.corrcoef(np.roll(clv, 4 * p), prof)[0, 1]), 2) for p in range(4)]
        cut = start - lead + B[i0] - PRE
        b = B[i0:] - B[i0] + PRE
        b = b[b < DUR]
        k = np.arange(len(b))
        if resid < 0.022:
            p = np.polyfit(k, b, 1)
            spb1, off, warp = float(p[0]), float(p[1]), None
        else:
            spb1, off, warp = float((b[-1] - b[0]) / (len(b) - 1)), float(b[0]), [round(float(x), 3) for x in b]
        err = float(np.abs(b - (off + k * spb1)).max())
        # 4. Fuerza de cada medio tiempo (0..1)
        st = .35 * e + .65 * l
        hb = np.interp(np.arange(0, len(b) - .5, .5), k, b) + B[i0] - PRE
        acc = np.array([st[(t > x - .04) & (t < x + .04)].max() for x in hb])
        lo, hi = np.percentile(acc, 10), np.percentile(acc, 97)
        acc = np.clip((acc - lo) / (hi - lo + 1e-9), 0, 1)
        # 5. Corte final: mismo volumen en todas, entrada y salida suaves
        full = os.path.join(tmp, 'b.wav')
        subprocess.run([FF, '-y', '-loglevel', 'error', '-ss', f'{cut:.4f}', '-t', str(DUR), '-i', src, '-ac', '2', '-ar', '44100', '-c:a', 'pcm_f32le', full], check=True)
        x, sr = sf.read(full)
        x = x * (0.14 / np.sqrt((x ** 2).mean()))
        x = np.tanh(x * .95) / .95 if np.abs(x).max() > .95 else x
        x = x / max(1, np.abs(x).max() / .97)
        a, o = int(.12 * sr), int(1.6 * sr)
        x[:a] *= np.linspace(0, 1, a)[:, None]
        x[-o:] *= np.linspace(1, 0, o)[:, None]
        sf.write(full, x, sr, subtype='PCM_16')
        out = 'ritmo_' + sid + '.m4a'
        subprocess.run([FF, '-y', '-loglevel', 'error', '-i', full, '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', '-map_metadata', '-1', os.path.join(HERE, out)], check=True)
    info = {'id': sid, 'title': title, 'style': style, 'file': 'Canciones/' + out, 'bpm': round(60 / spb1, 3), 'offset': round(off, 3), 'dur': DUR, 'sp': sp,
            'acc': [round(float(v), 2) for v in acc]}
    if warp:
        info['beats'] = warp
    log = f"{sid:15s} pulso {60 / spb1:7.2f} claridad {q:.2f} desvío {err * 1000:4.0f} ms {'MAPA' if warp else ''} corte {cut:.2f}s compás {[round(v, 2) for v in sc4]} clave {clave} · {len(b)} pulsos · graves/todo en 0 ¼ ½ ¾ {[(round(a, 1), round(c, 1)) for a, c in sub]}{' MEDIO' if half else ''}"
    return info, log


def main():
    want = set(sys.argv[1:])
    jf = os.path.join(HERE, 'canciones_ritmo.json')
    old = {c['id']: c for c in json.load(open(jf, encoding='utf8'))} if os.path.exists(jf) else {}
    todo = [i for i in LISTA if not want or i[0] in want]
    with ThreadPoolExecutor(4) as ex:
        for info, log in ex.map(one, todo):
            old[info['id']] = info
            print(log.encode('ascii', 'replace').decode(), flush=True)
    songs = [old[i[0]] for i in LISTA if i[0] in old]
    with open(jf, 'w', encoding='utf8') as fh:
        json.dump(songs, fh, ensure_ascii=False)
    html = os.path.join(HERE, '..', 'soroban-interactivo.html')
    src = open(html, encoding='utf8', newline='').read()
    data = '/*CANCIONES*/\n' + ',\n'.join('    ' + json.dumps(c, ensure_ascii=False, separators=(',', ':')) for c in songs) + '\n    /*FIN CANCIONES*/'
    new, n = re.subn(r'/\*CANCIONES\*/.*?/\*FIN CANCIONES\*/', lambda m: data, src, count=1, flags=re.S)
    if n:
        open(html, 'w', encoding='utf8', newline='').write(new)
        print('datos copiados en soroban-interactivo.html')
    else:
        print('OJO: no encontré las marcas en soroban-interactivo.html')


if __name__ == '__main__':
    main()
