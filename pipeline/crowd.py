"""The people who play every pick, and what comes up with them more than with everyone else.

Side A adds the picks together, which blurs them when they have little in common.
This goes back to the listeners instead.
"""
import numpy as np
from model import SMOOTH

KNOWN = 50              # listeners an item needs before it's used here
ENOUGH = 25             # people needed before there's anything worth saying
SIZE, LIFT = 100, 0.5   # play down huge libraries, and things everyone plays
LEAST, FLOOR = 4, 0.08  # how many of those people have to play something: 4 of them, and 8%


class Crowd:
    def __init__(self, X, n):
        self.m = int((n >= KNOWN).sum())            # items are sorted by listeners
        self.B = X.tocsc()[:, :self.m].astype(np.float32); self.B.data[:] = 1
        self.T = self.B.T.tocsr()
        self.say = (np.asarray(self.B.sum(1)).ravel() + SIZE) ** -0.5
        self.down = (n[:self.m] + SMOOTH) ** -LIFT

    def common(self, picks):
        """Scores, how many of the people play each item, and how many people there are."""
        if max(picks) >= self.m:
            return np.zeros(self.m), np.zeros(self.m), 0
        everyone = np.asarray(self.B[:, picks].sum(1)).ravel() == len(picks)
        people = int(everyone.sum())
        both = self.T @ everyone.astype(np.float32)
        score = (self.T @ (everyone * self.say).astype(np.float32)) * self.down
        score[both < max(LEAST, FLOOR * people)] = 0; score[picks] = 0
        return score, both, people
