"""Turn the song and the transitions into the timeline of the rough cut.

usage: timeline.py plan.json framing.json outdir --lang he [--line 5.6] [--times times.json] [--labels 1]
Without times.json every sung line gets the same length, so the result shows the order and the pace, not the real song.
times.json: {"lines": [start of every line in seconds], "end": seconds}, measured from the finished song.
"""
import argparse, json, os, subprocess
p = argparse.ArgumentParser(); p.add_argument('plan'); p.add_argument('framing'); p.add_argument('out'); p.add_argument('--lang', default='he')
p.add_argument('--line', type=float, default=5.6); p.add_argument('--intro', type=float, default=11); p.add_argument('--gap', type=float, default=9); p.add_argument('--outro', type=float, default=11)
p.add_argument('--times'); p.add_argument('--labels', type=int, default=1); p.add_argument('--clip', nargs='*', default=[], help='id=file.mp4 for pages that are already animated')
a = p.parse_args(); ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')); os.makedirs(a.out, exist_ok=True)
plan, FR = json.load(open(a.plan)), json.load(open(a.framing)); song = plan['song'][a.lang]; TR = {t['to']: t for t in plan['transitions']['items']}
at = a.intro; lines = []; real = json.load(open(a.times)) if a.times else None
for s in song['sections']:
    if not s['lines']:
        if lines and s is not song['sections'][-1]: at += a.gap                          # an instrumental part keeps the last picture
        continue
    for l in s['lines']:
        lines.append({'text': l['text'], 'page': 'p18' if l['page'] == 'moral' else l['page'], 'start': at}); at += a.line
END = at + a.outro
if real:
    assert len(real['lines']) == len(lines), (len(real['lines']), len(lines))
    for l, t in zip(lines, real['lines']): l['start'] = t
    END = real['end']
for l, n in zip(lines, lines[1:] + [{'start': END - a.outro if not real else END}]): l['end'] = min(n['start'], l['start'] + a.line * 1.25)
seg = [{'id': 'cover', 'start': 0}]
for l in lines:
    if l['page'] != seg[-1]['id']: seg.append({'id': l['page'], 'start': l['start'] - .35})   # the new picture is open when the line is sung
for g, n in zip(seg, seg[1:] + [{'start': END}]): g['end'] = n['start']
pages = []
for g in seg:
    f = FR[g['id']]; t = TR.get(g['id']); q = {'id': g['id'], 'picture': os.path.join(ROOT, f['picture']), 'crop': f['rows'], 'start': round(g['start'], 3), 'end': round(g['end'], 3), 'shots': f['camera_rough_cut']}
    for c in a.clip:
        if c.split('=', 1)[0] == g['id'] and not any(x.get('clip') and x['id'] == g['id'] for x in pages): q['clip'] = os.path.abspath(c.split('=', 1)[1])   # the first time only
    if t: q['enter'] = {'direction': t['direction'], 'spot': [t['landing']['x'], t['landing']['y'], t['landing']['w']], **({'origin': t['origin']} if t.get('origin') else {})}
    pages.append(q)
labels = [{'id': 'title', 'kind': 'title', 'dir': 'rtl' if a.lang == 'he' else 'ltr', 'text': song.get('title_on_screen') or song['title'], 'sub': song.get('sub', ''), 'style': 'left:0;right:0;top:0;bottom:370px'}] if a.labels else []
if a.labels: labels += [{'id': f'l{i:02d}', 'text': l['text'], 'dir': 'rtl' if a.lang == 'he' else 'ltr'} for i, l in enumerate(lines)]
json.dump(labels, open(a.out + '/labels.json', 'w'), ensure_ascii=False)
if labels: subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'labels.js'), a.out + '/labels.json', a.out + '/labels'], check=True)
L = [{'png': f'{a.out}/labels/title.png', 'start': .8, 'end': a.intro * .52}] + [{'png': f'{a.out}/labels/l{i:02d}.png', 'start': l['start'], 'end': l['end']} for i, l in enumerate(lines)] if a.labels else []
json.dump({'pages': pages, 'labels': L}, open(a.out + '/timeline.json', 'w'), ensure_ascii=False, indent=1)
print(f'{len(pages)} pictures, {len(lines)} lines, {END:.0f} s |', ' '.join(f"{q['id']}:{q['end'] - q['start']:.0f}" for q in pages))
