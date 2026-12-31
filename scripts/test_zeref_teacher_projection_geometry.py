import math,random,unittest
from zeref_teacher_projection_geometry import conflict_multiplier,segment_scale
class Geometry(unittest.TestCase):
    def test_conflicting_direction(self):
        g=[1.,2.];d=[2.,3.]; x=sum(a*b for a,b in zip(g,d)); k=conflict_multiplier(x,5.)
        p=[a-k*b for a,b in zip(d,g)];self.assertAlmostEqual(sum(a*b for a,b in zip(p,g)),0.)
        self.assertEqual(conflict_multiplier(-1,5),0.)
    def test_boundary_and_zero(self):
        self.assertEqual(segment_scale(1,1,1,1),0.)
        self.assertEqual(segment_scale(1,-1,1,1),1.)
        self.assertEqual(segment_scale(1,0,0,1),1.)
        self.assertAlmostEqual(segment_scale(0,0,4,1),.5)
    def test_random(self):
        rng=random.Random(73357)
        for _ in range(2000):
            x=[rng.uniform(-1,1) for _ in range(7)];norm=math.sqrt(sum(v*v for v in x))
            x=[v/max(norm,1)*rng.random() for v in x];d=[rng.uniform(-2,2) for _ in x]
            dot=lambda a,b:sum(v*w for v,w in zip(a,b))
            f=segment_scale(dot(x,x),dot(x,d),dot(d,d),1.)
            self.assertLessEqual(dot([v+f*w for v,w in zip(x,d)],[v+f*w for v,w in zip(x,d)]),1+1e-10)
            self.assertGreaterEqual(f,0);self.assertLessEqual(f,1)
            if f<1-1e-8:
                self.assertGreater(dot([v+(f+1e-8)*w for v,w in zip(x,d)],[v+(f+1e-8)*w for v,w in zip(x,d)]),1-1e-10)
if __name__=='__main__':unittest.main()
