"""Splits the cable into its own layer, so the page can hide it for Wi-Fi.
blender -b -P split.py -- all.png base.png outdir"""
import bpy, sys, numpy as np
a, b, out = sys.argv[sys.argv.index('--') + 1:]
def load(p):
    im = bpy.data.images.load(p); im.colorspace_settings.name = 'Non-Color'; w, h = im.size
    px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px); return px.reshape(h, w, 4), w, h
def save(px, p):
    h, w, _ = px.shape; im = bpy.data.images.new('o', w, h, alpha=True, float_buffer=False); im.colorspace_settings.name = 'Non-Color'
    im.pixels.foreach_set(np.clip(px, 0, 1).astype(np.float32).ravel()); im.filepath_raw = p; im.file_format = 'PNG'; im.save()
def blur(m, r):
    for ax in (0, 1):
        c = np.cumsum(np.pad(m, [(r + 1, r) if i == ax else (0, 0) for i in (0, 1)], mode='edge'), axis=ax)
        n = m.shape[ax]; k = 2 * r + 1
        m = (np.take(c, range(k, k + n), ax) - np.take(c, range(0, n), ax)) / k
    return m
A, w, h = load(a); B, _, _ = load(b)
prem = lambda i: i[..., :3] * i[..., 3:4]
d = np.abs(prem(A) - prem(B)).max(2) + np.abs(A[..., 3] - B[..., 3])
s = w / 2880
hard = blur((blur(d, round(2 * s)) > .010).astype(np.float32), round(3 * s)) > .35       # ignore stray noise
m = np.clip(blur((blur(hard.astype(np.float32), round(7 * s)) > .02).astype(np.float32), round(6 * s)) * 1.0, 0, 1)
C = A.copy(); C[..., 3] = A[..., 3] * m; C[C[..., 3] == 0] = 0
ys, xs = np.where(C[..., 3] > .004); t, bt, l, r = h - 1 - ys.max(), h - ys.min(), xs.min(), xs.max() + 1
print('CABLE BOX % l,t,w,h', *(round(v, 4) for v in (l / w * 100, t / h * 100, (r - l) / w * 100, (bt - t) / h * 100)))
save(C[h - bt:h - t, l:r], out + '/cable.png'); save(B, out + '/base.png')
