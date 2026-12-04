import unittest
import random
from fractions import Fraction
from threshold_selection import select_threshold

class Tests(unittest.TestCase):
    def test_ties(self):
        self.assertEqual(select_threshold([(0.8,1,1),(0.8,1,1),(0.6,1,1)], '0.5'), .8)
    def test_gate_denominator(self):
        self.assertIsNone(select_threshold([(.9,1,0),(.8,1,1)], '.75'))
    def test_floor(self):
        self.assertIsNone(select_threshold([(.54,1,1)], 1, .55))
    def test_precision(self):
        self.assertEqual(select_threshold([(.7499999,1,1)], 1), .7499999)
    def test_zero(self):
        self.assertEqual(select_threshold([(.2,1,0)], 0), 1)
    def test_invalid(self):
        for rows in [[], [(float('nan'),1,1)], [(.5,0,1)]]:
            with self.assertRaises(ValueError): select_threshold(rows, .5)
    def test_exhaustive_oracle(self):
        rng=random.Random(20261203)
        for _ in range(1000):
            rows=[(rng.randrange(11)/10, rng.randrange(2), rng.randrange(2)) for _ in range(20)] + [(0.5,1,1)]
            target=Fraction(rng.randrange(11),10); floor=rng.randrange(11)/10
            n=sum(y for _,y,_ in rows)
            candidates={floor,1.0}|{s for s,_,_ in rows if s>=floor}
            feasible=[t for t in candidates if Fraction(sum(y and ok and s>=t for s,y,ok in rows),n)>=target]
            self.assertEqual(select_threshold(rows,target,floor),max(feasible,default=None))

if __name__=='__main__': unittest.main()
