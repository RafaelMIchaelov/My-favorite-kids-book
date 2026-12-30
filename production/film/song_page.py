"""Build the private page of the film: the song ready to copy into Suno, and the finished film scene by scene.

usage: song_page.py outdir [plan.json]        reads production/meah-zraim-film.json and production/film/meah-zraim-framing.json
"""
import json, os, subprocess, sys
from PIL import Image
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')); OUT = sys.argv[1]; os.makedirs(OUT + '/img', exist_ok=True)
plan = json.load(open(sys.argv[2] if len(sys.argv) > 2 else ROOT + '/production/meah-zraim-film.json')); FR = json.load(open(ROOT + '/production/film/meah-zraim-framing.json'))
SONG, FILM = plan['song'], plan['film']
IDS = [c['page'] for c in FILM['scenes']]
for c in FILM['scenes']:   # a still of every scene, out of the finished film, strips included
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(c['starts_at'] + c['seconds'] * .45), '-i', f"{ROOT}/{FILM['file']}", '-frames:v', '1', '-vf', 'scale=800:450:flags=lanczos', '-q:v', '4', f"{OUT}/img/{c['page']}.jpg"], check=True)
g = FR['cover']; im = Image.open(f"{ROOT}/{g['picture']}").convert('RGB')
im.crop((130, 60, 1070, 1160)).save(OUT + '/img/hero.jpg', quality=80, optimize=True, progressive=True)   # the empty sky above the boy holds the title


def lyric(lang): return '\n\n'.join('\n'.join([s['tag']] + [l.get('suno') or l['text'] for l in s['lines']]) for s in SONG[lang]['sections'])   # "suno": the spelling the singer reads best


scenes = []
for c in FILM['scenes']:
    k = c['page']; q = {'id': k, 'at': f"{int(c['starts_at'] // 60)}:{int(c['starts_at'] % 60):02d}", 'n': 'השער' if k == 'cover' else str(int(k[1:]))}
    for lang in ('he', 'en'):
        q[lang] = [l['text'] for s in SONG[lang]['sections'] for l in s['lines'] if ('p18' if l['page'] == 'moral' else l['page']) == k]
    scenes.append(q)
data = {'scenes': scenes, 'song': {l: {'title': SONG[l]['title'], 'lyrics': lyric(l), 'style': SONG[l]['style'], 'exclude': SONG[l]['exclude']} for l in ('he', 'en')}}
page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'song_page.html'), encoding='utf-8').read()
open(OUT + '/index.html', 'w', encoding='utf-8').write(page.replace('/*DATA*/null', json.dumps(data, ensure_ascii=False).replace('</', '<\\/')))
print('page', os.path.getsize(OUT + '/index.html') // 1024, 'KB, pictures', sum(os.path.getsize(f'{OUT}/img/{f}') for f in os.listdir(OUT + '/img')) // 1024, 'KB; lyrics', {l: len(lyric(l)) for l in ('he', 'en')}, 'characters')
