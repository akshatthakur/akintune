"""The Akin Tune model.

Learned artists: a truncated SVD of the listener x artist matrix, normalised so
that big libraries and very popular artists don't dominate.

    score(i | picks) = g_i * E_i . sum(E_j for j in picks)

The score is a plain sum over the picks, so "because you picked X" is an exact
share of the score, not an approximation.

New artists: E is predicted from MusicBrainz facts with ridge regression.
"""
import numpy as np, scipy.sparse as sp, scipy.linalg as la
from sklearn.utils.extmath import randomized_svd

# Chosen on the validation listeners. 256 dimensions scored about 1% higher for twice the download.
DIM, SMOOTH, IN_POWER, STRETCH, OUT_POWER = 128, 60, 0.65, 0.25, 0.3
# Added to every listener's library size. Without it, a handful of people with ten
# albums each can claim a whole dimension and drag odd records into the results.
DAMP = 30


def embed(X, dim=DIM, seed=0):
    B = X.copy(); B.data = np.ones_like(B.data)
    n = np.asarray(B.sum(0)).ravel()
    B = sp.diags((np.diff(X.indptr) + DAMP) ** -0.5) @ B @ sp.diags((n + SMOOTH) ** -IN_POWER)
    _, s, Vt = randomized_svd(B.tocsr().astype(np.float32), dim, random_state=seed, n_iter=5)
    E = Vt.T * s ** STRETCH
    # Halfway to equal length, so no single pick drowns out the others.
    E /= np.sqrt(np.maximum(np.linalg.norm(E, axis=1, keepdims=True), 1e-9))
    return E.astype(np.float32), n


def out_scale(n):
    return ((np.asarray(n) + SMOOTH) ** (IN_POWER - OUT_POWER)).astype(np.float32)


def scorer(E, g):
    return lambda batch: np.stack([E[p].sum(0) for p in batch]) @ E.T * g


class NewArtists:
    """Ridge regression from facts (sparse) and collaborators' vectors (dense) to an artist's vector."""

    def __init__(self, reg_facts=3.0, reg_links=3.0):
        self.regs = reg_facts, reg_links

    def design(self, F, N):
        """F: artist x fact. N: row-normalised artist x learned-artist links."""
        a, b = self.regs
        near = N @ self.E
        return np.hstack([np.asarray(F.todense(), np.float32) / a ** .5, near / self.size / b ** .5,
                          (np.asarray(N.sum(1)) > 0).astype(np.float32), np.ones((F.shape[0], 1), np.float32)])

    def fit(self, F, N, E):
        self.E, self.size = E, float(np.linalg.norm(E, axis=1).mean())
        A = self.design(F, N)
        self.W = la.solve(A.T @ A + np.eye(A.shape[1], dtype=np.float32), A.T @ E, assume_a="pos")
        return self

    def predict(self, F, N):
        out = []
        for i in range(0, F.shape[0], 20000):
            out.append(self.design(F[i:i + 20000], N[i:i + 20000]) @ self.W)
        return np.vstack(out).astype(np.float32)
