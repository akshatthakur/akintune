"""The Akin Tune model.

Every artist has a vector E, an output scale g and a popularity term b.

    score(i | picks) = g_i * E_i . sum(E_j for j in picks) / sqrt(number of picks) + b_i

1. Start from a truncated SVD of the listener x artist matrix, normalised so that
   big libraries and big artists don't dominate.
2. Fine-tune on the task the app performs: show 1 to 10 of a listener's favourites
   and predict the hidden ones, with a softmax over every artist.

The score is a plain sum over the picks, so "because you picked X" is an exact
share of the score and not an approximation. The gradients are written out by
hand because the model is linear.
"""
import numpy as np, scipy.sparse as sp
from sklearn.utils.extmath import randomized_svd


class Adam:
    def __init__(self, shape, lr):
        self.m, self.v, self.t, self.lr = np.zeros(shape, np.float32), np.zeros(shape, np.float32), 0, lr

    def step(self, w, g, lr_scale):
        self.t += 1
        self.m *= .9; self.m += .1 * g
        np.square(g, out=g)
        self.v *= .99; self.v += .01 * g
        a = self.lr * lr_scale * np.sqrt(1 - .99 ** self.t) / (1 - .9 ** self.t)
        w -= a * self.m / (np.sqrt(self.v) + 1e-8)


def spectral(X, dim, correction=0.2, smooth=20, seed=0):
    """correction: how strongly to mark down popular artists when recommending."""
    B = X.copy(); B.data = np.ones_like(B.data)
    n = np.asarray(B.sum(0)).ravel()
    B = sp.diags(1 / np.sqrt(np.diff(X.indptr))) @ B @ sp.diags((n + smooth) ** -.5)
    _, s, Vt = randomized_svd(B.tocsr().astype(np.float32), dim, random_state=seed, n_iter=4)
    return (Vt.T * np.sqrt(s)).astype(np.float32), ((n + smooth) ** correction).astype(np.float32)


def train(X, dim=128, steps=300, batch=384, lr=1e-3, temperature=30.0, favourites=30, targets=100,
          seed=0, on_check=None, check=100):
    rng = np.random.default_rng(seed)
    E, g = spectral(X, dim, seed=seed)
    root = np.float32(np.sqrt(temperature / g.mean()))
    E *= root                                        # sets how peaked the softmax is
    b = np.zeros(X.shape[1], np.float32)
    lg = np.log(g)
    ranked = [X[u].indices[np.argsort(-X[u].data, kind="stable")][:targets] for u in range(X.shape[0])]
    ranked = [r for r in ranked if len(r) >= 12]
    opt = [Adam(E.shape, lr * float(np.abs(E).mean()) * 10), Adam(b.shape, lr * 10), Adam(lg.shape, lr * 5)]
    if on_check:
        on_check(0, E, np.exp(lg), b)
    order = np.array([], int)
    for step in range(steps):
        if len(order) < batch:
            order = np.concatenate([order, rng.permutation(len(ranked))])
        users, order = order[:batch], order[batch:]
        rows, cols, trow, tcol, tval, norm = [], [], [], [], [], []
        for i, u in enumerate(users):
            r = ranked[u]
            pool = min(favourites, len(r) - 2)
            pick = rng.permutation(pool)[:min(rng.integers(1, 11), pool)]
            rest = np.delete(r, pick)
            rows += [i] * len(pick); cols += r[pick].tolist(); norm += [len(pick) ** -.5] * len(pick)
            trow += [i] * len(rest); tcol += rest.tolist(); tval += [1 / len(rest)] * len(rest)
        S = sp.csr_matrix((np.float32(norm), (rows, cols)), (batch, len(b)))
        H = S @ E
        g = np.exp(lg)
        dot = H @ E.T
        Z = dot * g + b
        Z[rows, cols] = -1e4                         # a pick can't be its own answer
        Z -= Z.max(1, keepdims=True)
        np.exp(Z, out=Z)
        Z /= Z.sum(1, keepdims=True)
        Z[trow, tcol] -= np.float32(tval)
        Z /= batch
        gb = Z.sum(0)
        dot *= Z
        glg = dot.sum(0) * g
        Z *= g
        gE = Z.T @ H + S.T @ (Z @ E)
        s = min(1, (step + 1) / 20) * (0.5 + 0.5 * np.cos(np.pi * step / steps))
        for o, w, grad in zip(opt, (E, b, lg), (gE, gb, glg)):
            o.step(w, grad, s)
        if on_check and (step + 1) % check == 0:
            on_check(step + 1, E, np.exp(lg), b)
    return E, np.exp(lg), b


def scorer(E, g, b, popularity=1.0):
    def score(batch):
        H = np.stack([E[p].sum(0) / len(p) ** .5 for p in batch])
        return H @ E.T * g + popularity * b
    return score


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from common import connect, evaluate, load, make_cases
    ids, listeners, data = load(connect())
    cases = make_cases(data["valid"][1])

    def check(step, E, g, b):
        print(step, *[f"{evaluate(scorer(E, g, b), cases, k, listeners)['ndcg'].mean():.4f}" for k in (1, 3, 10)], flush=True)
    train(data["train"][1], steps=200, temperature=100, lr=3e-3, on_check=check)
