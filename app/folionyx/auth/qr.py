"""Minimal QR Code encoder (ISO/IEC 18004), standard library only, rendering to SVG.

Byte mode, error-correction level M, versions 1-20 (enough for an otpauth:// URI). The algorithm follows the
public structure used by Project Nayuki's QR Code generator (MIT): data codewords, Reed-Solomon ECC in GF(256),
interleaving, function patterns, the 8 masks with the standard penalty rules, and BCH-coded format / version bits.
"""

# (ecc codewords per block, number of blocks) for level M, versions 1..20
_ECC_M = [None, (10, 1), (16, 1), (26, 1), (18, 2), (24, 2), (16, 4), (18, 4), (22, 4), (22, 5), (26, 5),
          (30, 5), (22, 8), (22, 9), (24, 9), (24, 10), (28, 10), (28, 11), (26, 13), (26, 14), (26, 16)]
_FORMAT_BITS_M = 0  # level M has format indicator 00


def _raw_modules(ver):
    r = (16 * ver + 128) * ver + 64
    if ver >= 2:
        na = ver // 7 + 2
        r -= (25 * na - 10) * na - 55
        if ver >= 7:
            r -= 36
    return r


def _data_codewords(ver):
    ecc, blocks = _ECC_M[ver]
    return _raw_modules(ver) // 8 - ecc * blocks


def _gf_mul(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z & 0xFF


def _rs_divisor(degree):
    res = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            res[j] = _gf_mul(res[j], root)
            if j + 1 < degree:
                res[j] ^= res[j + 1]
        root = _gf_mul(root, 0x02)
    return res


def _rs_remainder(data, divisor):
    res = [0] * len(divisor)
    for b in data:
        factor = b ^ res.pop(0)
        res.append(0)
        for i, d in enumerate(divisor):
            res[i] ^= _gf_mul(d, factor)
    return res


def _alignment_positions(ver):
    if ver == 1:
        return []
    num = ver // 7 + 2
    step = (ver * 8 + num * 3 + 5) // (num * 4 - 4) * 2
    res = [ver * 4 + 10 - i * step for i in range(num - 1)] + [6]
    return list(reversed(res))


class QR:
    def __init__(self, data, mask=None):
        if isinstance(data, str):
            data = data.encode("utf-8")
        for ver in range(1, 21):
            cap = _data_codewords(ver) * 8
            need = 4 + (8 if ver <= 9 else 16) + len(data) * 8
            if need <= cap:
                break
        else:
            raise ValueError("data too long for this QR encoder")
        self.version, self.size = ver, ver * 4 + 17
        bits = []

        def put(val, n):
            bits.extend((val >> i) & 1 for i in range(n - 1, -1, -1))
        put(0b0100, 4)
        put(len(data), 8 if ver <= 9 else 16)
        for b in data:
            put(b, 8)
        put(0, min(4, cap - len(bits)))
        put(0, (-len(bits)) % 8)
        pad = 0xEC
        while len(bits) < cap:
            put(pad, 8)
            pad ^= 0xEC ^ 0x11
        cw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
        self._codewords = self._add_ecc(cw)
        n = self.size
        self.m = [[False] * n for _ in range(n)]
        self.fn = [[False] * n for _ in range(n)]
        self._function_patterns()
        self._draw_codewords(self._codewords)
        if mask is None:
            best, mask = None, 0
            for k in range(8):
                self._apply_mask(k)
                self._format_bits(k)
                p = self._penalty()
                if best is None or p < best:
                    best, mask = p, k
                self._apply_mask(k)
        self.mask = mask
        self._apply_mask(mask)
        self._format_bits(mask)

    def _add_ecc(self, data):
        ver = self.version
        ecc_len, nblocks = _ECC_M[ver]
        raw = _raw_modules(ver) // 8
        nshort = nblocks - raw % nblocks
        short_len = raw // nblocks
        div = _rs_divisor(ecc_len)
        blocks, k = [], 0
        for i in range(nblocks):
            dl = short_len - ecc_len + (0 if i < nshort else 1)
            dat = data[k:k + dl]
            k += dl
            ecc = _rs_remainder(dat, div)
            if i < nshort:
                dat = dat + [None]
            blocks.append(dat + ecc)
        out = []
        for i in range(len(blocks[0])):
            for j, b in enumerate(blocks):
                if i != short_len - ecc_len or j >= nshort:
                    out.append(b[i])
        return out

    def _set(self, x, y, dark):
        self.m[y][x] = dark
        self.fn[y][x] = True

    def _function_patterns(self):
        n = self.size
        for i in range(n):
            self._set(6, i, i % 2 == 0)
            self._set(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        d = max(abs(dx), abs(dy))
                        self._set(x, y, d not in (2, 4))
        pos = _alignment_positions(self.version)
        last = len(pos) - 1
        for i, a in enumerate(pos):
            for j, b in enumerate(pos):
                if (i == 0 and j == 0) or (i == 0 and j == last) or (i == last and j == 0):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self._set(a + dx, b + dy, max(abs(dx), abs(dy)) != 1)
        self._format_bits(0)
        if self.version >= 7:
            rem = self.version
            for _ in range(12):
                rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
            bits = self.version << 12 | rem
            for i in range(18):
                bit = (bits >> i) & 1 == 1
                a, b = n - 11 + i % 3, i // 3
                self._set(a, b, bit)
                self._set(b, a, bit)

    def _format_bits(self, mask):
        data = _FORMAT_BITS_M << 3 | mask
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = (data << 10 | rem) ^ 0x5412
        n = self.size

        def g(i):
            return (bits >> i) & 1 == 1
        for i in range(6):
            self._set(8, i, g(i))
        self._set(8, 7, g(6))
        self._set(8, 8, g(7))
        self._set(7, 8, g(8))
        for i in range(9, 15):
            self._set(14 - i, 8, g(i))
        for i in range(8):
            self._set(n - 1 - i, 8, g(i))
        for i in range(8, 15):
            self._set(8, n - 15 + i, g(i))
        self._set(8, n - 8, True)

    def _draw_codewords(self, data):
        n, i = self.size, 0
        total = len(data) * 8
        right = n - 1
        while right >= 1:
            if right == 6:
                right = 5
            for vert in range(n):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = n - 1 - vert if upward else vert
                    if not self.fn[y][x] and i < total:
                        self.m[y][x] = (data[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            right -= 2

    def _apply_mask(self, k):
        f = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
             lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
             lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
             lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0][k]
        for y in range(self.size):
            for x in range(self.size):
                if not self.fn[y][x] and f(x, y):
                    self.m[y][x] = not self.m[y][x]

    def _penalty(self):
        """Standard penalty rules N1-N4 (finder-like patterns counted with a run history, as in the reference encoder)."""
        n, m, p = self.size, self.m, 0

        def add_history(run, hist):
            if hist[0] == 0:
                run += n            # light border before the first run
            hist.insert(0, run)
            del hist[7:]

        def count(hist):
            k = hist[1]
            core = k > 0 and hist[2] == hist[4] == hist[5] == k and hist[3] == k * 3
            return (1 if core and hist[0] >= k * 4 and hist[6] >= k else 0) + (1 if core and hist[6] >= k * 4 and hist[0] >= k else 0)

        def scan(line):
            score, color, run, hist = 0, False, 0, [0] * 7
            for v in line:
                if v == color:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    add_history(run, hist)
                    if not color:
                        score += count(hist) * 40
                    color, run = v, 1
            if color:
                add_history(run, hist)
                run = 0
            add_history(run + n, hist)
            return score + count(hist) * 40
        for y in range(n):
            p += scan(m[y])
        for x in range(n):
            p += scan([m[y][x] for y in range(n)])
        for y in range(n - 1):
            for x in range(n - 1):
                c = m[y][x]
                if c == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    p += 3
        dark = sum(sum(r) for r in m)
        total = n * n
        k = (abs(dark * 20 - total * 10) + total - 1) // total - 1
        return p + k * 10

    def svg(self, scale=6, border=4):
        n = self.size
        parts = []
        for y in range(n):
            for x in range(n):
                if self.m[y][x]:
                    parts.append("M%d,%dh1v1h-1z" % (x + border, y + border))
        dim = n + border * 2
        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" shape-rendering="crispEdges" '
                'role="img" aria-label="QR code"><rect width="100%%" height="100%%" fill="#fff"/><path d="%s" fill="#000"/></svg>'
                % (dim, dim, dim * scale, dim * scale, "".join(parts)))


def svg(text, scale=6):
    return QR(text).svg(scale)
