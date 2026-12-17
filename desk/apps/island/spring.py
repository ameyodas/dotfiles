"""The damped spring the pill's size, corner radius and opacity follow."""


class Spring:
    """Damped spring towards a target: a slight overshoot, like the real thing."""

    def __init__(self, v, k=300.0, damping=27.0):
        self.v = self.target = float(v)
        self.vel = 0.0
        self.k, self.d = k, damping

    def step(self, dt):
        while dt > 0:
            h = min(dt, 1 / 240)
            a = self.k * (self.target - self.v) - self.d * self.vel
            self.vel += a * h
            self.v += self.vel * h
            dt -= h

    def settled(self):
        return abs(self.target - self.v) < 0.2 and abs(self.vel) < 0.4

    def snap(self):
        self.v, self.vel = self.target, 0.0
