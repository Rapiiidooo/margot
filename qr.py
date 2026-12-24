"""A QR code (ISO/IEC 18004) in a terminal's text, for a phone to read an address of 230 bytes at most."""
from itertools import groupby

# For each size from 1 to 9, at the lowest level of correction: its blocks, then the data and the correction bytes of each.
SIZES = [(1, 19, 7), (1, 34, 10), (1, 55, 15), (1, 80, 20), (1, 108, 26), (2, 68, 18), (2, 78, 20), (2, 97, 24), (2, 116, 30)]
MASKS = [
    lambda x, y: (x + y) % 2,
    lambda x, y: y % 2,
    lambda x, y: x % 3,
    lambda x, y: (x + y) % 3,
    lambda x, y: (y // 2 + x // 3) % 2,
    lambda x, y: x * y % 2 + x * y % 3,
    lambda x, y: (x * y % 2 + x * y % 3) % 2,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2,
]


def remainder(value, size, by):
    """What is left of a number, moved by as many bits as the divisor has after its first, once divided without carries."""
    value <<= by.bit_length() - 1
    for k in range(size + by.bit_length() - 2, by.bit_length() - 2, -1):
        value ^= (value >> k & 1) * (by << (k - by.bit_length() + 1))
    return value


def times(a, b):
    """A product in the field of 256 elements that the correction uses."""
    made = 0
    while b:
        made, a, b = made ^ a * (b & 1), a << 1 ^ (a >> 7) * 0x11D, b >> 1
    return made


def correction(data, count):
    """The bytes that let a reader mend a damaged code."""
    by, root = [1], 1
    for _ in range(count):
        by = [a ^ times(b, root) for a, b in zip([*by, 0], [0, *by])]
        root = times(root, 2)
    left = list(data) + [0] * count
    for k in range(len(data)):
        first = left[k]
        for n, one in enumerate(by):
            left[k + n] ^= times(one, first)
    return left[len(data):]


def message(text):
    """The code's size, and its bits in the order they are drawn."""
    data = text.encode()
    size = next((k + 1 for k, (blocks, each, _) in enumerate(SIZES) if len(data) + 2 <= blocks * each), None)
    if not size:
        raise ValueError("too long for this QR code")
    blocks, each, mends = SIZES[size - 1]
    bits = f"0100{len(data):08b}" + "".join(f"{one:08b}" for one in data) + "0000"
    filled = [int(bits[k:k + 8], 2) for k in range(0, len(bits), 8)]
    filled += [0xEC, 0x11] * each * blocks
    parts = [filled[k * each:(k + 1) * each] for k in range(blocks)]
    woven = [one for row in zip(*parts) for one in row] + [one for row in zip(*(correction(part, mends) for part in parts)) for one in row]
    return size, "".join(f"{one:08b}" for one in woven) + "0" * 7


def code(text):
    """The code's rows, True where it is dark."""
    size, bits = message(text)
    wide = 17 + 4 * size
    grid = {}

    def square(x, y, rings):
        """A square seen from its middle, whose rings are dark or light."""
        reach = len(rings) - 1
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                if 0 <= x + dx < wide and 0 <= y + dy < wide:
                    grid[x + dx, y + dy] = rings[max(abs(dx), abs(dy))]

    for k in range(wide):
        grid[k, 6] = grid[6, k] = k % 2 == 0
    for x, y in ((3, 3), (wide - 4, 3), (3, wide - 4)):
        square(x, y, [True, True, False, True, False])
    middles = [] if size == 1 else [6, 4 * size + 10] if size < 7 else [6, 2 * size + 8, 4 * size + 10]
    for x in middles:
        for y in middles:
            if (x, y) not in ((6, 6), (6, middles[-1]), (middles[-1], 6)):
                square(x, y, [True, False, True])
    if size > 6:
        told = size << 12 | remainder(size, 6, 0b1111100100101)
        for k in range(18):
            grid[wide - 11 + k % 3, k // 3] = grid[k // 3, wide - 11 + k % 3] = bool(told >> k & 1)

    def formatted(mask):
        """What says the level of correction and the mask, twice."""
        kind = 0b01 << 3 | mask
        told = (kind << 10 | remainder(kind, 5, 0b10100110111)) ^ 0b101010000010010
        around = [(8, y) for y in (0, 1, 2, 3, 4, 5, 7, 8)] + [(x, 8) for x in (7, 5, 4, 3, 2, 1, 0)]
        apart = [(wide - 1 - k, 8) for k in range(8)] + [(8, wide - 7 + k) for k in range(7)]
        return {at: bool(told >> k & 1) for where in (around, apart) for k, at in enumerate(where)} | {(8, wide - 8): True}

    grid |= formatted(0)
    free, columns = [], [x for x in range(wide - 1, 0, -2) if x > 6] + [5, 3, 1]
    for n, x in enumerate(columns):
        for y in range(wide) if n % 2 else reversed(range(wide)):
            free += [at for at in ((x, y), (x - 1, y)) if at not in grid]

    def masked(mask):
        whole = grid | formatted(mask) | {at: (bit == "1") != (not MASKS[mask](*at)) for at, bit in zip(free, bits)}
        return [[whole[x, y] for x in range(wide)] for y in range(wide)]

    def cost(rows):
        """How much a reader may stumble on it: long runs, blocks, and what looks like a corner."""
        lines = ["".join(" #"[one] for one in line) for line in [*rows, *zip(*rows)]]
        runs = sum(long - 2 for line in lines for _, run in groupby(line) if (long := len(list(run))) > 4)
        blocks = 3 * sum(rows[y][x] == rows[y][x + 1] == rows[y + 1][x] == rows[y + 1][x + 1] for y in range(wide - 1) for x in range(wide - 1))
        corners = 40 * sum(line.count(one) for line in lines for one in ("# ### #    ", "    # ### #"))
        return runs + blocks + corners

    return min((masked(mask) for mask in range(8)), key=cost)


def drawn(text):
    """The code in a terminal, two of its rows in each line of text, white around it whatever the terminal's own colours."""
    rows = code(text)
    wide = len(rows) + 4
    light = [[True] * wide] * 2 + [[True] * 2 + [not one for one in row] + [True] * 2 for row in rows] + [[True] * wide] * 2
    light += [[True] * wide] * (len(light) % 2)
    return "\n".join(f"\033[97;40m{''.join(' ▄▀█'[2 * a + b] for a, b in zip(*light[k:k + 2]))}\033[0m" for k in range(0, len(light), 2))
