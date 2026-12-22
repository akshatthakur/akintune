"""Simple recommenders the factorization has to beat."""
import numpy as np, scipy.linalg as la, scipy.sparse as sp


def popularity(listeners):
    return lambda batch: np.tile(listeners.astype(np.float32), (len(batch), 1))


def item_similarity(X, shrink=20, power=0.5):
    """Cosine similarity between artists' audiences, summed over the picks."""
    B = X.copy(); B.data = np.ones_like(B.data)
    B = sp.csr_matrix(B.multiply(1 / np.sqrt(np.diff(B.indptr))[:, None]))  # big libraries count for less
    C = B.tocsc(); T = C.T.tocsr()
    norm = np.sqrt(np.asarray(C.multiply(C).sum(0)).ravel())
    n = np.asarray((C > 0).sum(0)).ravel()
    def score(batch):
        out = []
        for p in batch:
            s = np.asarray((T @ C[:, p]).todense())
            s = s / (norm[:, None] ** (2 * power) * norm[p][None] ** (2 * (1 - power)) + shrink * 1e-3)
            out.append(s.sum(1))
        return np.stack(out)
    return score


def ease(X, size, reg):
    """EASE (Steck 2019) on the most popular artists. Strong, but its weight matrix is far too big for a browser."""
    B = X[:, :size].copy(); B.data = np.ones_like(B.data)
    G = np.asarray((B.T @ B).todense(), dtype=np.float32)
    G[np.diag_indices(size)] += reg
    c, low = la.cho_factor(G, overwrite_a=True, check_finite=False)
    P = la.cho_solve((c, low), np.eye(size, dtype=np.float32), check_finite=False)
    W = -P / np.diag(P)[None]
    W[np.diag_indices(size)] = 0
    def score(batch):
        out = np.full((len(batch), X.shape[1]), -1e9, np.float32)
        for i, p in enumerate(batch):
            out[i, :size] = W[p[p < size]].sum(0)
        return out
    return score
