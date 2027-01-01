"""Carry the closed-pose Touring measurements into both fitted door pairs."""
from copy import deepcopy
from math import isclose


def coach_stations(touring):
    """Return an independent profile. No measured vertex or guessed hole enters it."""
    fitted = deepcopy(touring)
    for j in range(8):
        key = 'Perforated metal' + ('.%03d' % j if j else '')
        plan = fitted['bore_probes'][key]
        rows = plan['rays_mm']
        if plan['axis'] != 'Y' or len(rows) != 450 or any(len(row) != 12 for row in rows):
            raise ValueError('Missing Touring door stations for ' + key)
        front = j % 4 < 2
        old_centre = (-295.24 if front else 713.334) + 109*(j%2)
        if not isclose(sum(r[0] for r in rows)/len(rows), old_centre, abs_tol=.00001):
            raise ValueError('Station origin does not match Touring for ' + key)
        # All five bore shots and the land ray travel with the same physical plate.
        dx = ((-519, -737) if front else (-278, -496))[j%2]
        for row in rows:
            for i in range(0, 12, 2):
                row[i] = round(row[i]+dx, 5)
    return fitted
