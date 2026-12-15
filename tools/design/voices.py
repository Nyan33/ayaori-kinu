# SPDX-License-Identifier: GPL-3.0-only
"""Original Kinu factory sources. Offline synthesis only; no recording inputs.

Motion in the spectral models is constructed before quantization, one partial
at a time. Kinu does the performance crossfades, filtering, ADSR, FX and MIDI.
For release builds the already-authored media is the source of truth.
"""
import base64
import hashlib
import json
from pathlib import Path

import numpy as np

RATE = 32000
TAU = np.pi * 2
sin, exp = np.sin, np.exp


def hz(key):
    return 440 * 2 ** ((key - 69) / 12)


def clock(seconds):
    return np.arange(round(seconds * RATE)) / RATE


def noise(t, seed, center, width):
    """Band-limited mechanical/air excitation with a repeatable phase mask."""
    rng = np.random.default_rng(seed)
    f = np.fft.rfftfreq(len(t), 1 / RATE)
    shape = exp(-.5 * ((f - center) / width)**2) * np.minimum(1, f / 220)
    y = np.fft.irfft(shape * np.exp(1j * TAU * rng.random(len(f))), n=len(t))
    return y / np.std(y)


def sample(y, root, *, gain=100, tracking=True, repeat=None):
    """Original, mono, tracked attack/body or crossfaded cycle in Kinu format."""
    y = y - np.mean(y)
    if repeat is None:
        fade = min(round(.05 * RATE), len(y)//5)
        y[-fade:] *= .5 + .5 * np.cos(np.linspace(0, np.pi, fade))
    peak = np.max(abs(y))
    if not np.isfinite(peak) or peak < 1.e-6:
        raise ValueError("Invalid source")
    pcm = np.rint(y * (30600 / peak)).astype('<i2').tobytes()
    data = [RATE, 1, base64.b64encode(pcm).decode('ascii')]
    start, ms = repeat or (0, 0)
    return [1, int(tracking), int(repeat is not None), gain, 0, root,
            0, len(y), start, len(y), ms, data]


def piano(key, length, stiffness, strike, detune, felt, brightness, hardness, *, lid=0):
    """Hammer strike on coupled strings. Detune and second decay vary by partial.

    Low and high velocity layers share phases, tuning and sympathetic strings.
    Harder strikes put more energy into rapidly damped upper modes, not just gain.
    """
    t = clock(length)
    f = hz(key)
    amp = np.zeros_like(t)
    for n in range(1, min(29, int(7300/f))):
        freq = f * n * np.sqrt((1 + stiffness*n*n)/(1 + stiffness))
        contact = np.sinc(n * (.045 - hardness*.025))
        force = sin(np.pi*strike*n) / (n**(1.47 - lid*.32))
        body = 1 + .26*exp(-((freq-560)/185)**2) + .32*exp(-((freq-2280)/730)**2)
        a = force * contact * body * exp(-(n-1) / (brightness * (.51+hardness)))
        d = felt * (.87 + .26*n + .020*n*n)
        bend = (6+hardness*16)*.013*(1-exp(-t/.013))/1731
        phase = TAU * freq * (t + bend) + 1.36*sin(n*1.745) + .43*sin(n*4.86) + lid*.26*n
        spread = TAU * freq * (2**(detune/1200)-1) * t
        direct = .48*sin(phase) + .32*sin(phase+spread+.21*n) + .2*sin(phase-.73*spread-.37*n)
        amp += a * (direct*exp(-d*t) + .34*sin(phase-.5)*exp(-d*.34*t))
    hammer = (.012 + .026*hardness) * noise(t, 283+key, 1300+1900*hardness, 1080)
    body = .042*sin(TAU*118*t) + .027*sin(TAU*231*t)
    y = amp*(1-exp(-t*(194+156*hardness))) + hammer*exp(-t*96) + body*exp(-t*49)
    if lid > 0:
        # Bright soundboard: two early reflections; a longer high-frequency tail.
        for delay, weight in [(0.0071, .24), (0.0145, .15)]:
            k = round(delay*RATE)
            y[k:] += y[:-k]*weight
    elif lid < 0:
        # Felt has a slow hammer, audible wood and the lid closed.
        y *= 1-exp(-t*92)
        y += (.17*sin(TAU*139*t)+.06*sin(TAU*307*t))*exp(-t*40)
    return sample(y, key)


def electric(key, pluck, pickup, length, mute, wire, snap, strength):
    """Position-dependent string excitation through a magnetic pickup."""
    t = clock(length)
    f = hz(key)
    # First 30 ms of finger/pick tension settle into a steady pitch.
    phase = TAU * f * (t + (.007 + .02*strength + .055*snap)*.022*(1-exp(-t/.022)))
    y = np.zeros_like(t)
    for n in range(1, min(45, int(5400/f))):
        s = sin(np.pi*n*pluck) * sin(np.pi*n*pickup)
        a = s * n**(-1.39) * exp(-(n-1) / (wire*(.52+strength)))
        d = mute * (.84 + .16*n + .0085*n*n)
        y += a * exp(-d*t) * sin(phase*n*np.sqrt(1 + .000006*(n*n-1)) + .07*n)
    buzz = noise(t, 7301+key, 1650+snap*1250, 970)
    fret = sin(TAU*(f*18.7)*t) * exp(-t*118) + .35*buzz*exp(-t*67)
    y *= 1-exp(-t*(420+strength*940))
    y += (.015+snap*.10)*strength*fret + .004*buzz*exp(-t*27*mute)
    return sample(np.tanh((3+snap*1.3)*y), key)


def fm(key, ratio, index, fall, body, length, *, second=0, skew=0):
    t = clock(length)
    p = TAU*hz(key)*t
    mod = index * exp(-t*fall) * sin(p*ratio + second*sin(p*(ratio+1))*exp(-t*fall*2))
    y = (sin(p + mod) + skew*sin(2*p + .2*mod)) * exp(-t*body)
    return sample(y, key)


def mallet(key, ratios, amplitudes, decay, length=2.2, noise_level=.04):
    t = clock(length)
    y = noise(t, 411+key, 2350, 1260)*noise_level*exp(-t*165)
    for n, (r, a, d) in enumerate(zip(ratios, amplitudes, decay, strict=True)):
        y += a * exp(-t/d) * sin(TAU*hz(key)*r*t + n*.37)
    return sample(y, key)


def table(gain=100):
    return [0, 1, 0, gain, 0, 60, 0, 0, 0, 0, 0, None]


def drive(db=101, tone=5800, out=-75, mix=70, bias=2):
    return (1, mix, db, bias, tone, out)


def chorus(rate=48, depth=26, mix=22, width=75, delay=18):
    return (2, mix, rate, depth, width, delay)


def eq(low=0, mid=0, center=950, high=0):
    return (3, 100, low, mid, center, high)


def delay(ms=375, feedback=27, mix=16, tone=4800, width=134):
    return (4, mix, ms, feedback, tone, width)


def room(ms=1480, mix=15, damp=54, pre=18, width=120):
    return (5, mix, pre, ms, damp, width)


def comp(threshold=-180, ratio=25, attack=92, release=143, mix=80):
    return (6, mix, threshold, ratio, attack, release)


class Library:
    def __init__(self, path, gains=None):
        self.path = Path(path)
        self.path.mkdir()
        self.gains = gains or {}
        self.names = {}

    def add(self, family, name, osc, env, filt, fx, *, a=None, b=None,
            mod=(71, 0, 0), vel=12, key=10, morph=0, level=-60,
            fine_a=0, motion=(5, 1, 0), extra=None):
        """osc: A shape/tune, B shape/tune/fine, nominal B mix.
        filt: cutoff/edge/sweep. mod: rate x100, depth, spread.
        M1 opens filter, M2 changes layer balance, M3 adjusts texture
        (table shape or sample gain), M4 spreads the two sources.
        """
        tag = family + ' - ' + name
        if tag in self.names:
            raise ValueError('Duplicate sound: ' + tag)
        path = self.path / family
        path.mkdir(exist_ok=True)
        bright = 32
        # Unipolar macros start inside their useful ranges, not at a clamp.
        if a is not None and b is not None:
            colour = (3, 6, -62)
        elif a is not None:
            colour = (3, 3, 53 if osc[2] < 55 else -49)
        else:
            colour = (3, 2, 53 if osc[0] < 55 else -49)
        # Primary matrix rows: cutoff, blend, texture, width. Keep bass mono at rest.
        balance = -44 if osc[5] + vel > 68 else 42
        routes = [(1, 0, bright), (2, 1, balance), colour, (4, 8, -82), (4, 9, 82),
                  (7, 1, vel), (8, 0, key), motion if morph == 0 else (7, 0, morph)]
        if extra is not None:
            routes[-1] = extra
        macros = [12, 9, 4, 0 if 'Bass' in family else 6]
        chain = [[i, kind, mix, 1, *params]
                 for i, (kind, mix, *params) in enumerate(fx, 1)]
        layers = [fine_a, a or table(), b or table(), macros,
                  *[[src, dst, amt, 1] for src, dst, amt in routes],
                  [len(chain)+1, len(chain), *chain]]
        patch = dict(kinu=1, level=self.gains.get(tag, level),
                     knobs=[*osc, *env, *filt, *mod], layers=layers)
        raw = json.dumps(patch, separators=(',', ':')).encode()
        key = hashlib.sha256(raw).hexdigest()
        if key in self.names.values():
            raise ValueError('Duplicate bank: ' + tag)
        self.names[tag] = key
        (path / (name + '.kinu')).write_bytes(raw)


def sub_hit(key, attack_hz, drop_ms, decay, drive, grit, *, bend=0., chirp=0., ring=0.):
    """Damped membrane with a two-stage pitch drop and a separate beater."""
    t = clock(min(3.2, 4/decay))
    speed = drop_ms*.001
    fast = attack_hz*speed*(1-exp(-t/speed))
    drift = bend*.23*(1-exp(-t/.23))
    phase = TAU*(hz(key)*t + fast + drift)
    low = sin(phase + chirp*exp(-t*17)*sin(2*phase))
    tone = np.tanh(drive*(low + ring*sin(phase*2.997)*exp(-t*8)))
    tick = noise(t, 830+key, 3380, 1490)*grit*exp(-t*216)
    return sample(tone*exp(-t*decay) + tick, key)


def growl(key, formants, speed, length, harmonic, *, sustain=False):
    """Morph two resonant spectral peaks continuously along a vowel path."""
    t = clock(length)
    base = hz(key)
    y = np.zeros_like(t)
    w = .5-.5*np.cos(TAU*speed*t)
    a, b, c, d = formants
    for n in range(1, min(55, int(5200/base))):
        x = base*n
        voice = exp(-((x - (a+w*(b-a)))/(45+.23*x))**2)
        vowel = exp(-((x - (c+w*(d-c)))/(75+.11*x))**2)
        am = (.17 + 1.9*voice + 1.55*vowel) / n**.71
        y += am * sin(TAU*t*x+.22*sin(n*.31) + .1*harmonic*n*sin(TAU*speed*t))
    y += .72*sin(TAU*t*base)
    return sample(np.tanh(y*1.72), key, repeat=(int(.3*RATE), 80) if sustain else None)


def drawbars(key, ratios, weights, perc, speed):
    """Tonewheel footage expressed as harmonic ratios, with short key percussion."""
    t = clock(1.67)
    p = TAU*hz(key)*t + .041*sin(TAU*speed*t)
    y = sum(v*sin(p*n + .175*n) for n,v in zip(ratios, weights, strict=True))
    y += perc * sin(3*p) * exp(-t*14) + noise(t, 123, 4350, 1300)*.05*exp(-t*280)
    return sample(y, key, repeat=(round(.36*RATE), 84))


def ensemble(key, detunes, weights, brightness, bloom, *, reed=False):
    """Bowed/air gesture. Several independently wandering oscillators per partial."""
    t = clock(2.17)
    f = hz(key)
    y = np.zeros_like(t)
    for i, cents in enumerate(detunes):
        p = TAU*f*2**(cents/1200)*t + .245*sin(TAU*(4.84+i*.24)*t + 1.6*i)
        for n, weight in enumerate(weights, 1):
            breath = 1-exp(-t*(11+24/(bloom*max(1,n))))
            env = breath * (1+.051*sin(TAU*(1.71+.12*n)*t + n))
            spread = .056*n*sin(TAU*(2.1-.06*i)*t + n*.7)
            y += weight * env * sin(n*p + i*(.48 if reed else 1.57) + spread)
    y += noise(t, 314+key, 2280, 1140)*brightness*(.1+exp(-t*16))
    return sample(y, key, repeat=(round(.88*RATE), 103))


def texture(key, kind):
    """Short unpitched transients or sweeps, built from fresh excitation noise."""
    t = clock(2.05 if kind in ('rise','fall') else 1.15)
    p = TAU*hz(key)*t
    if kind == 'rise':
        pitch = TAU*hz(key)*(np.exp2(1.76*t)-1)/(1.76*np.log(2))
        y = sin(pitch+.55*sin(2*pitch))*t*t + noise(t, 302, 4700, 1450)*t**3*.087
    elif kind == 'fall':
        pitch = TAU*hz(key)*(1-exp(-t*1.25))/1.25
        y = np.tanh(2.83*sin(pitch+2*sin(2.02*pitch))*exp(-t*1.7))
        y += noise(t, 710, 1230, 760)*exp(-t*3)*.14
    elif kind == 'hat':
        raw = sum(np.sign(sin(p*h)) for h in (11.4, 17.127, 21.33, 21.719, 24.9, 28.1))
        y = (.143*raw+noise(t, 923, 7050, 1910))*exp(-t*19)
    elif kind == 'snare':
        y = noise(t, 609, 3240, 2150)*exp(-t*17)*.49 + sin(p+1.84*(1-exp(-t*68)))*exp(-t*24)
    elif kind == 'clap':
        y = noise(t, 194, 1310, 541)*sum(exp(-(t-a)*d)*(t>=a) for a,d in
                                         [(0,180),(.011,133),(.022,143),(.036,19)])
    else:
        raise ValueError(kind)
    return sample(y, key)
