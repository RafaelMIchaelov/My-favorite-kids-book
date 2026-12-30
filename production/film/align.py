"""Find when every line of the song is sung.

usage: align.py words.json plan.json he times.json --end 262.4
words.json: [{"word", "start", "end"}, ...] from a transcription of the finished song with word times (faster-whisper, word_timestamps=True).
The heard words are matched to the written ones even when some are misheard or missing. Result: {"lines": [...], "end"} for timeline.py --times.
"""
import argparse, json, re
from difflib import SequenceMatcher
p = argparse.ArgumentParser(); p.add_argument('words'); p.add_argument('plan'); p.add_argument('lang'); p.add_argument('out'); p.add_argument('--end', type=float, required=True)


def plain(w):
    w = re.sub('[\u0591-\u05C7]', '', w.lower()); w = w.translate(str.maketrans('ךםןףץ', 'כמנפצ')); return re.sub(r"[^\w]", '', w)


def like(a, b): return 1.0 if a == b else SequenceMatcher(None, a, b, autojunk=False).ratio()


def align(lines, heard, end):
    """lines: list of texts; heard: list of (word, start, end). Returns the start of every line and the share of its words that were found."""
    W = [(i, plain(w)) for i, l in enumerate(lines) for w in re.split(r'[\s\u05BE\-–]+', l) if plain(w)]
    H = [(plain(w), s, e) for w, s, e in heard if plain(w)]; n, m = len(W), len(H); GAP = -.45
    S = [[0.0] * (m + 1) for _ in range(n + 1)]; B = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1): S[i][0] = i * GAP; B[i][0] = 1
    for j in range(1, m + 1): S[0][j] = 0; B[0][j] = 2                      # words heard before the first line cost nothing
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            k = like(W[i - 1][1], H[j - 1][0]); c = (S[i - 1][j - 1] + (2 * k - 1 if k > .55 else -1.2), S[i - 1][j] + GAP, S[i][j - 1] + GAP * .6)
            S[i][j] = max(c); B[i][j] = c.index(S[i][j])
    i, j, hit = n, m, {}
    while i or j:
        b = B[i][j]
        if i and j and b == 0:
            if like(W[i - 1][1], H[j - 1][0]) > .55: hit[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif b == 1 or not j: i -= 1
        else: j -= 1
    pace = sorted(H[b][1] - H[a][1] for a, b in zip(range(m - 1), range(1, m)))[m // 2] if m > 2 else .5
    starts, found = [], []
    for l in range(len(lines)):
        idx = [k for k, w in enumerate(W) if w[0] == l]; got = [k for k in idx if k in hit]; found.append(len(got) / max(len(idx), 1))
        starts.append(H[hit[got[0]]][1] - (got[0] - idx[0]) * pace if got else None)
    for l, s in enumerate(starts):                                          # a line that was not heard at all: evenly between its neighbours
        if s is None:
            a = max([k for k in range(l) if starts[k] is not None], default=None); b = min([k for k in range(l + 1, len(starts)) if starts[k] is not None], default=None)
            lo, hi = starts[a] if a is not None else 0, starts[b] if b is not None else end; ia, ib = a if a is not None else -1, b if b is not None else len(starts)
            starts[l] = lo + (hi - lo) * (l - ia) / (ib - ia)
    for l in range(1, len(starts)): starts[l] = max(starts[l], starts[l - 1] + .6)
    return [round(s, 2) for s in starts], found


if __name__ == '__main__':
    a = p.parse_args(); song = json.load(open(a.plan))['song'][a.lang]; L = [l['text'] for s in song['sections'] for l in s['lines']]
    st, found = align(L, [(w['word'], w['start'], w['end']) for w in json.load(open(a.words))], a.end)
    json.dump({'lines': st, 'end': a.end}, open(a.out, 'w'))
    for l, s, f in zip(L, st, found): print(f'{s:7.2f}  {f:4.0%}  {l}' + ('   <- check by ear' if f < .5 else ''))
