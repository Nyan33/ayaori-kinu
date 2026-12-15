# SPDX-License-Identifier: GPL-3.0-only
"""First 24 patches, worked in small families rather than randomizing a macro grid."""
from voices import (chorus, comp, delay, drive, electric, eq, fm, mallet, piano, room)


def signature(bank):
    add = bank.add
    for name, spec, env, filt, fx in (
        ('Maple Grand', (62, 3.9, .00021, .126, 2.5, 1.06, 9.5),
         (2, 1400, 70, 295), (3560, 25, 4), [eq(10, -13, 410, 7), room(1460, 14)]),
        ('Muted Felt', (59, 3.4, .00011, .187, .63, 1.32, 4.7),
         (9, 1470, 53, 553), (783, 4, -3), [eq(-10, 9, 320, -10), room(2640, 24, 67, 25)]),
        ('Saloon Upright', (64, 2.82, .00047, .092, 9.7, 1.43, 13.5),
         (1, 1270, 45, 154), (4220, 12, 8), [eq(-19, 24, 1570, 15), drive(57, 6500, -38, 17), room(790, 12)]),
    ):
        add('Piano', name, (0, 0, 0, 0, 0, 3), env, filt, fx, vel=86,
            a=piano(*spec, .08, lid=-1 if name=='Muted Felt' else 0),
            b=piano(*spec, 1., lid=-1 if name=='Muted Felt' else 0), morph=11, level=-39)

    add('Keys', 'Tine and Timber', (0, 0, 0, 0, 0, 2), (3, 1780, 53, 360), (2080, 22, 9),
        [drive(82, 4200, -51, 36), chorus(45, 17, 26), room(1570, 17)],
        a=fm(62, 1., .49, 5, .82, 3.8, skew=.12),
        b=fm(62, 13.985, 1.28, 8.5, 1.07, 3.2, second=.28, skew=.3), vel=77, morph=14)
    add('Keys', 'Reed Wires', (0, 0, 25, 0, -3, 10), (6, 1160, 21, 182), (1370, 53, 11),
        [drive(118, 3940, -74, 46, 8), eq(-8, 23, 720, -13), room(780, 10)],
        a=fm(55, 1., 1.27, 4.1, 1.38, 3., skew=.26), vel=24, mod=(491, 4, 5), motion=(5, 6, -21))
    add('Keys', 'Crystal FM', (0, 0, 0, 12, 3, 4), (2, 1550, 22, 670), (4260, 16, 5),
        [chorus(41, 28, 32), delay(281, 19, 13), room(2050, 21)],
        a=fm(64, 6., 1.04, 4.5, .71, 3.6), b=fm(69, 3.01, .89, 11.2, 1.8, 1.53), vel=43,
        mod=(117, 0, 13), morph=14)

    for name, spec, env, filt, fx in (
        ('Fingerboard', (40, .245, .167, 3.35, 1.03, 10, .09),
         (3, 1230, 50, 124), (1170, 11, 6), [eq(8, -14, 470, 11), comp(-198, 29, 151)]),
        ('Chrome Pick', (43, .092, .128, 2.65, 1.28, 17.1, .47),
         (1, 840, 41, 79), (2550, 34, 3), [drive(89, 4900, -66, 50), eq(13, 27, 1300, 8), comp()]),
        ('Thumb Slap', (41, .32, .249, 1.76, 2.22, 23., .98),
         (1, 515, 34, 85), (2420, 38, 9), [eq(11, -46, 650, 37), comp(-240, 46, 84, 78)]),
    ):
        add('Electric Bass', name, (0, 0, 0, 0, 0, 8), env, filt, fx, vel=76, key=16,
            a=electric(*spec, .12), b=electric(*spec, .97), morph=19, level=-35)

    add('Synth Bass', 'Acid - Citrus Line', (49, 0, 74, 0, 2, 21), (2, 246, 31, 74), (241, 97, 30),
        [drive(138, 6000, -98, 68), delay(193, 21, 8)], mod=(303, 4, 0), vel=28, morph=13)
    add('Synth Bass', 'Retro Analog - Moondial', (70, 0, 44, -12, 7, 24), (5, 427, 63, 144), (398, 42, 16),
        [drive(65, 3200, -40, 35), eq(12, -9, 580, 16)], mod=(67, 7, 2), vel=12, fine_a=-4, motion=(5, 2, 6))
    add('Synth Bass', 'Reese - Tunnel Lights', (49, 0, 50, 0, 19, 42), (23, 1280, 81, 247), (970, 32, -6),
        [drive(94, 2900, -76, 61), chorus(27, 13, 12), eq(12, -14, 420, 5)], fine_a=-19,
        mod=(45, 21, 7), vel=8, motion=(5, 1, 12))
    add('Hard Bass', 'Donk - Steel Toe', (0, 0, 13, 0, 0, 7), (1, 331, 4, 55), (1230, 36, 16),
        [drive(161, 5660, -82, 68, 0), eq(6, -8, 425, 5)],
        a=fm(41, 2.995, 4.34, 14., 3.1, 1.4, second=.61), vel=11, morph=8)
    add('Hard Bass', 'Distorted - Arc Welder', (48, 0, 73, -12, 3, 21), (2, 143, 57, 75), (623, 63, 24),
        [drive(237, 4900, -102, 93, -6), eq(13, -23, 2180, 11), comp(-152, 37)],
        mod=(204, 14, 0), vel=18, motion=(5, 3, 23))
    add('Hard Bass', 'Modulated - Iron Jaw', (92, 0, 24, 0, 4, 26), (3, 364, 75, 96), (693, 81, 6),
        [drive(174, 3720, -104, 79), eq(9, 33, 790, -11)],
        mod=(400, 73, 4), vel=13, motion=(5, 1, 31))

    add('Lead', 'Violet Ribbon', (52, 0, 47, 0, 10, 37), (11, 437, 64, 311), (1410, 35, 11),
        [chorus(86, 28, 28), delay(375, 34, 18), room(1580, 15)],
        mod=(514, 4, 24), vel=10, fine_a=-8, motion=(5, 0, 3))
    add('Lead', 'Pocket Console', (75, 0, 22, 12, 0, 7), (1, 168, 64, 47), (6250, 13, 3),
        [eq(-20, 15, 1370, 10), delay(127, 17, 15)], mod=(645, 4, 0), vel=11, motion=(5, 1, 8))
    add('Lead', 'Glass Reed', (32, 0, 91, 12, 4, 10), (64, 545, 74, 463), (1160, 41, 4),
        [chorus(24, 18, 19), room(2450, 21)], mod=(506, 17, 8), vel=20, motion=(5, 1, 7))
    add('Pad', 'Slow Aurora', (34, 0, 63, 0, 12, 41), (553, 1560, 82, 1890), (924, 29, -7),
        [chorus(31, 47, 28), delay(390, 25, 10), room(4100, 34, 52)],
        fine_a=-7, mod=(19, 41, 39), vel=14, motion=(5, 1, 16), level=-76)
    add('Pad', 'Temple Air', (8, 0, 87, 19, -8, 16), (247, 2150, 44, 2680), (2970, 41, 3),
        [eq(-14, -9, 950, 10), chorus(18, 17, 27), room(5020, 39, 68)],
        mod=(34, 20, 19), vel=12, motion=(5, 7, -21), level=-83)
    add('Pad', 'Velvet Fifths', (68, 0, 45, 7, 5, 29), (922, 1880, 78, 1960), (626, 32, 7),
        [chorus(13, 27, 33), room(3200, 32, 70)],
        mod=(13, 29, 25), vel=9, motion=(5, 0, -12), level=-71)

    add('Pluck', 'Koto Thread', (0, 0, 25, 12, -3, 8), (2, 488, 18, 334), (2200, 21, 7),
        [delay(281, 26, 22), room(1790, 19)],
        a=electric(62, .118, .22, 1.86, 3.02, 17., .31, .76), vel=7, morph=16)
    add('Pluck', 'Vapor Pearls', (41, 0, 74, 12, 6, 14), (3, 409, 0, 262), (501, 54, 29),
        [chorus(63, 26, 18), delay(375, 28, 26), room(1940, 23)], mod=(160, 10, 22), vel=26, morph=17)
    add('Pluck', 'Ceramic Drops', (0, 0, 0, 0, 0, 6), (2, 565, 6, 505), (2760, 36, 6),
        [delay(188, 31, 22), room(2550, 24, 47)],
        a=mallet(67, [1, 2.47, 4.92, 7.3], [1, .31, .17, .08], [.52, .23, .056, .04], 1.58),
        b=fm(67, 3., 1.4, 17., 2.1, 1.81), vel=42, morph=13)
