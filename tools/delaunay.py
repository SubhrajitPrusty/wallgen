"""Delaunay triangulation in plain Python.

Importing scipy takes longer than triangulating a typical wallpaper, so this
is used for small point sets. It is the Guibas-Stolfi divide and conquer
algorithm. Coordinates must be integers, which makes every test exact.
"""


def triangulate(points):
    """Return the triangles as tuples of three (x, y) points"""
    pts = sorted(set(points))
    if len(pts) < 3:
        return []
    # Directed edges; e ^ 1 is edge e reversed. For each: its start point and
    # the next/previous edge counterclockwise around that point.
    org, onext, oprev = [], [], []

    def ccw(a, b, c):
        ax, ay = a
        return (b[0] - ax) * (c[1] - ay) > (b[1] - ay) * (c[0] - ax)

    def in_circle(a, b, c, d):
        dx, dy = d
        ax, ay = a[0] - dx, a[1] - dy
        bx, by = b[0] - dx, b[1] - dy
        cx, cy = c[0] - dx, c[1] - dy
        return (
            (ax * ax + ay * ay) * (bx * cy - cx * by)
            + (bx * bx + by * by) * (cx * ay - ax * cy)
            + (cx * cx + cy * cy) * (ax * by - bx * ay)
        ) > 0

    def make(a, b):
        e = len(org)
        org.extend((a, b))
        onext.extend((e, e + 1))
        oprev.extend((e, e + 1))
        return e

    def splice(a, b):
        an, bn = onext[a], onext[b]
        oprev[an], oprev[bn] = b, a
        onext[a], onext[b] = bn, an

    def connect(a, b):
        """Edge from the end of a to the start of b"""
        e = make(org[a ^ 1], org[b])
        splice(e, oprev[a ^ 1])
        splice(e ^ 1, b)
        return e

    def delete(e):
        for e in (e, e ^ 1):
            splice(e, oprev[e])
            org[e] = None

    def build(lo, hi):
        """Triangulate pts[lo:hi]; return its two outermost hull edges"""
        if hi - lo == 2:
            a = make(pts[lo], pts[lo + 1])
            return a, a ^ 1
        if hi - lo == 3:
            p, q, r = pts[lo:hi]
            a, b = make(p, q), make(q, r)
            splice(a ^ 1, b)
            if ccw(p, q, r):
                connect(b, a)
            elif ccw(p, r, q):
                c = connect(b, a)
                return c ^ 1, c
            return a, b ^ 1

        mid = (lo + hi) // 2
        ldo, ldi = build(lo, mid)
        rdi, rdo = build(mid, hi)
        # Lower common tangent of the two halves
        while True:
            if ccw(org[rdi], org[ldi], org[ldi ^ 1]):
                ldi = oprev[ldi ^ 1]
            elif ccw(org[ldi], org[rdi ^ 1], org[rdi]):
                rdi = onext[rdi ^ 1]
            else:
                break
        base = connect(rdi ^ 1, ldi)
        if org[ldi] == org[ldo]:
            ldo = base ^ 1
        if org[rdi] == org[rdo]:
            rdo = base
        # Join them from bottom to top
        while True:
            start, end = org[base], org[base ^ 1]
            left = onext[base ^ 1]
            left_ok = ccw(org[left ^ 1], end, start)
            if left_ok:
                after = onext[left]
                while in_circle(end, start, org[left ^ 1], org[after ^ 1]):
                    delete(left)
                    left, after = after, onext[after]
            right = oprev[base]
            right_ok = ccw(org[right ^ 1], end, start)
            if right_ok:
                after = oprev[right]
                while in_circle(end, start, org[right ^ 1], org[after ^ 1]):
                    delete(right)
                    right, after = after, oprev[after]
            if not left_ok and not right_ok:
                return ldo, rdo
            if not left_ok or (
                right_ok
                and in_circle(
                    org[left ^ 1], org[left], org[right], org[right ^ 1]
                )
            ):
                base = connect(right, base ^ 1)
            else:
                base = connect(base ^ 1, left ^ 1)

    build(0, len(pts))

    triangles = []
    for e, p in enumerate(org):
        if p is None:
            continue
        # Walk the face on the left, report it from its lowest edge
        f = oprev[e ^ 1]
        g = oprev[f ^ 1]
        if e < f and e < g and oprev[g ^ 1] == e:
            q, r = org[f], org[g]
            if ccw(p, q, r):
                # calcCenter leans towards the last corner, so vary which
                # one that is or all the colors shift to one side
                turn = len(triangles) % 3
                triangles.append(((p, q, r), (q, r, p), (r, p, q))[turn])
    return triangles
