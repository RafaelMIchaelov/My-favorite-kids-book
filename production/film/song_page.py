"""Build the private page of the film: the song ready to copy into Suno, and the film scene by scene with its transitions.

usage: song_page.py outdir [plan.json]        reads production/meah-zraim-film.json and production/film/meah-zraim-framing.json
"""
import html, json, os, sys
from PIL import Image
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')); OUT = sys.argv[1]; os.makedirs(OUT + '/img', exist_ok=True)
plan = json.load(open(sys.argv[2] if len(sys.argv) > 2 else ROOT + '/production/meah-zraim-film.json')); FR = json.load(open(ROOT + '/production/film/meah-zraim-framing.json'))
SONG, TR = plan['song'], {t['to']: t for t in plan['transitions']['items']}
WIN = {'cover': [600, 700, 1200], 'p01': [600, 480, 1060], 'p02': [600, 338, 1200], 'p03': [600, 400, 1200], 'p04': [600, 1000, 1200], 'p06': [600, 338, 1200], 'p07': [600, 400, 1200], 'p08': [600, 800, 1200], 'p09': [600, 985, 1200], 'p11': [600, 900, 1200],
       'p12': [700, 395, 1400], 'p13': [600, 338, 1200], 'p14': [730, 484, 1460], 'p16': [600, 345, 1200], 'p17': [600, 530, 1200], 'p18': [600, 620, 1200]}
IDS = ['cover'] + [f'p{i:02d}' for i in range(1, 19)]
for k in IDS:
    f = FR[k]; im = Image.open(f"{ROOT}/{f['picture']}").convert('RGB')
    if f.get('rows'): im = im.crop((0, f['rows'][0], im.width, f['rows'][1]))
    if k == 'p10': im = Image.open(ROOT + '/production/film/song-page/p10_last_frame.jpg').convert('RGB')
    x, y, w = WIN.get(k, [im.width / 2, im.height / 2, min(im.width, im.height * 16 / 9)]); h = w * 9 / 16; y = min(max(y, h / 2), im.height - h / 2)
    im.crop((round(x - w / 2), round(y - h / 2), round(x + w / 2), round(y + h / 2))).resize((800, 450), Image.LANCZOS).save(f'{OUT}/img/{k}.jpg', quality=78, optimize=True, progressive=True)
g = FR['cover']; im = Image.open(f"{ROOT}/{g['picture']}").convert('RGB')
im.crop((130, 60, 1070, 1160)).save(OUT + '/img/hero.jpg', quality=80, optimize=True, progressive=True)   # the empty sky above the boy holds the title


def lyric(lang): return '\n\n'.join('\n'.join([s['tag']] + [l.get('suno') or l['text'] for l in s['lines']]) for s in SONG[lang]['sections'])   # "suno": the spelling the singer reads best


scenes = []
for k in IDS:
    q = {'id': k, 'n': 'השער' if k == 'cover' else str(int(k[1:]))}
    for lang in ('he', 'en'):
        q[lang] = [l['text'] for s in SONG[lang]['sections'] for l in s['lines'] if ('p18' if l['page'] == 'moral' else l['page']) == k]
    if k in TR: q['t'] = TR[k]['he']
    scenes.append(q)
data = {'scenes': scenes, 'song': {l: {'title': SONG[l]['title'], 'lyrics': lyric(l), 'style': SONG[l]['style'], 'exclude': SONG[l]['exclude']} for l in ('he', 'en')}}
page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'song_page.html'), encoding='utf-8').read()
open(OUT + '/index.html', 'w', encoding='utf-8').write(page.replace('/*DATA*/null', json.dumps(data, ensure_ascii=False).replace('</', '<\\/')))
print('page', os.path.getsize(OUT + '/index.html') // 1024, 'KB, pictures', sum(os.path.getsize(f'{OUT}/img/{f}') for f in os.listdir(OUT + '/img')) // 1024, 'KB; lyrics', {l: len(lyric(l)) for l in ('he', 'en')}, 'characters')
