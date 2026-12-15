# SPDX-License-Identifier: GPL-3.0-only
"""The remaining 27 basses. Refer to first.py for the other nine."""
from voices import chorus, comp, delay, drive, electric, eq, fm, growl, room, sub_hit


def bass(bank):
    add = bank.add
    # Electric. A/B pick and finger sources are excited independently.
    add('Electric Bass', 'Foam Mute', (0, 0, 12, 0, 0, 3), (2, 300, 6, 48), (510, 8, 10),
        [drive(82, 1700, -62, 33), eq(21, 12, 330, -21)],
        a=electric(38, .23, .216, 1.04, 4.8, 5.2, .02, .38), vel=9, morph=16)
    add('Electric Bass', 'Fretless Singing', (0, 0, 0, 0, -2, 14), (26, 1350, 58, 173), (908, 27, -4),
        [eq(4, 33, 615, 12), chorus(37, 17, 15), room(710, 8)],
        a=electric(45, .197, .098, 3.4, .79, 10, .02, .35),
        b=fm(45, 1., 1.66, 1.7, .55, 3.1, skew=.16), vel=43,
        mod=(459, 1, 3), motion=(5, 1, 4))
    add('Electric Bass', 'Palm Pick', (0, 0, 0, 0, 0, 4), (1, 420, 10, 57), (1770, 47, 19),
        [eq(9, -18, 330, 19), drive(104, 3300, -65, 55), comp(-169, 41, 52, 74)],
        a=electric(40, .073, .149, 1.47, 2.67, 14.5, .47, .77),
        b=electric(40, .064, .084, 1.19, 3.9, 21, .71, .98), vel=56, morph=12)
    add('Electric Bass', 'Pop Octaves', (0, 0, 0, 12, 1, 4), (1, 622, 22, 111), (1990, 17, 8),
        [eq(14, -34, 960, 24), comp(-205, 51, 83, 91)],
        a=electric(41, .251, .205, 1.95, 1.7, 17, .53, .68),
        b=electric(50, .125, .096, 1.05, 2.95, 24, .93, 1.), vel=51, morph=16)
    add('Electric Bass', 'Overdrive Flats', (0, 0, 48, 0, 2, 11), (7, 1910, 54, 158), (876, 31, 8),
        [drive(227, 2680, -113, 90, -7), eq(14, 38, 815, -17), comp(-201, 26)],
        a=electric(38, .157, .186, 3.22, .97, 7.3, .11, .83), vel=11, morph=10)

    # Synth. Two Acid slopes, wide and hollow Reese intervals and pulse stacks.
    add('Synth Bass', 'Acid - Staccato Lime', (74, 0, 50, 12, -1, 3), (1, 189, 4, 58), (183, 99, 35),
        [drive(172, 3850, -92, 63, 11), eq(6, 27, 1920, -9), delay(151, 14, 7)],
        vel=11, mod=(392, 3, 0), morph=29)
    add('Synth Bass', 'Reese - Night Freight', (69, 0, 47, 0, 34, 43), (18, 1460, 78, 368), (555, 66, 13),
        [chorus(41, 18, 24), drive(121, 2350, -67, 68), eq(11, -34, 850, -15)],
        fine_a=-32, mod=(27, 25, 16), vel=7, motion=(5, 0, 16))
    add('Synth Bass', 'Retro Analog - Short Stack', (42, 0, 74, 12, -6, 14), (7, 286, 21, 79), (214, 47, 21),
        [eq(23, 7, 390, -10), comp(-197, 31, 49, 85)],
        vel=17, morph=17, mod=(201, 5, 0))
    add('Synth Bass', 'Synth - Rubber Rail', (32, 0, 93, 12, 0, 22), (6, 312, 64, 106), (580, 83, 19),
        [drive(121, 3250, -71, 66), eq(9, -16, 765, 11)], vel=22, extra=(6, 3, -54))
    add('Synth Bass', 'Synth - Clockwork FM', (0, 0, 62, 0, 8, 6), (2, 709, 29, 68), (1310, 32, 7),
        [eq(17, 21, 1230, 10), comp(-215, 34, 75)],
        a=fm(41, 4., 1.62, 5.4, 1.12, 2.8, second=.5, skew=.11), vel=16, morph=12)
    add('Synth Bass', 'Modulated - Rubber Talk', (0, 0, 13, 0, 0, 23), (12, 950, 81, 137), (1106, 29, 3),
        [drive(83, 3800, -44, 64), eq(18, 17, 1510, 5)],
        a=growl(38, (333, 780, 2600, 1150), 2., 2.7, .25, sustain=True), mod=(200, 21, 1),
        vel=11, motion=(5, 1, 21))
    add('Synth Bass', 'Misc - Hollow Tube', (0, 0, 74, 0, -5, 11), (4, 441, 8, 270), (1530, 24, 4),
        [drive(97, 2800, -72, 32), delay(225, 21, 12), room(664, 11)],
        a=fm(43, 1.995, 2.5, 11., 2.18, 1.37, skew=-.08), mod=(333, 3, 6), vel=13, morph=16)

    # Hard bass. Short donks, hardstyle, held, and moving midrange registers.
    add('Hard Bass', 'Donk - Clay Pipe', (0, 0, 0, 0, 0, 8), (2, 241, 0, 81), (2685, 31, 7),
        [drive(153, 3440, -78, 68, 0), eq(25, 21, 466, -4), room(431, 6)],
        a=fm(43, 1.997, 3.74, 18., 3., 1.33, skew=.16),
        b=fm(43, 5., 2.93, 26., 7., .77, second=.24), vel=46, morph=7)
    add('Hard Bass', 'Hardstyle - Blast Furnace', (0, 0, 45, 0, 3, 5), (1, 880, 7, 72), (1740, 76, 22),
        [drive(268, 5680, -109, 99, 8), eq(8, 26, 920, -5), comp(-161, 52, 24, 81)],
        a=sub_hit(38, 179, 17., 2., 1.31, .073, bend=5.1, chirp=1.42, ring=.5), vel=12, morph=12)
    add('Hard Bass', 'Distorted - Buzzsaw', (52, 0, 54, 7, -13, 14), (3, 556, 55, 73), (1910, 43, 13),
        [drive(206, 7150, -126, 87, 2), eq(14, -24, 2190, -16), comp(-163, 28)],
        fine_a=3, mod=(615, 9, 4), vel=17, motion=(5, 3, 19))
    add('Hard Bass', 'Modulated - Grinder', (0, 0, 26, 0, -2, 18), (6, 930, 82, 133), (1440, 69, 3),
        [drive(227, 4590, -126, 94, 6), eq(21, -19, 530, 13)],
        a=growl(38, (770, 262, 1120, 2350), 4., 1.86, .68, sustain=True),
        mod=(600, 41, 1), vel=9, motion=(5, 1, 19))
    add('Hard Bass', 'Neuro - Pressure Leak', (0, 0, 0, 0, 4, 15), (33, 1612, 71, 189), (1810, 51, -12),
        [drive(201, 5080, -112, 80), eq(12, 27, 2410, -21), chorus(44, 29, 13)],
        a=growl(40, (177, 1220, 1600, 2710), .73, 2.6, .35, sustain=True),
        b=growl(40, (502, 210, 2230, 885), 1.7, 2.7, .84, sustain=True),
        mod=(116, 46, 9), vel=26, motion=(5, 1, 33))
    add('Hard Bass', 'Fuzz - Copper Teeth', (74, 0, 94, 12, 1, 14), (6, 340, 74, 106), (677, 54, 6),
        [drive(277, 2470, -143, 92, -22), eq(26, 14, 890, 4)],
        mod=(47, 7, 0), vel=19, extra=(6, 3, -31))
    add('Hard Bass', 'Stab - Split Concrete', (0, 0, 67, -12, -3, 14), (1, 373, 0, 112), (1210, 42, 16),
        [drive(190, 6260, -113, 88, 4), eq(16, 35, 620, 0), delay(250, 22, 10)],
        a=fm(40, 4.98, 3.7, 9., 3.1, 1.4, second=1.6), vel=15, morph=11)

    # No octave offset on the clean sub voices. E1 plays at 41.2 Hz.
    for name, spec, env, filt, fx, colour, vel in (
        ('808 - Long Tail', (38, 87, 18., .86, 1.12, .028), (1, 2150, 33, 408),
         (1060, 9, 5), [eq(11, 12, 390, 2)], 0, 5),
        ('808 - Drill Floor', (38, 99, 27., 1.33, 2.29, .039), (1, 1350, 51, 203),
         (1580, 35, 8), [drive(136, 3780, -84, 69), eq(16, 19, 860, -5)], 19, 9),
        ('808 - Pocket Kick', (41, 151, 13., 4.37, 1.91, .104), (1, 436, 0, 134),
         (2290, 39, 12), [eq(14, -28, 630, 21), comp(-191, 47, 118, 63)], 0, 6),
        ('808 - Metal Heel', (40, 195, 9., 2.53, 1.74, .22), (1, 781, 12, 93),
         (2060, 37, 19), [drive(172, 6190, -101, 82, 7), eq(7, 28, 1470, 11)], 43, 16),
        ('808 - Velvet Drop', (39, 41, 63., 1.51, 1.19, .013), (4, 1490, 29, 311),
         (616, 14, 4), [drive(69, 2220, -43, 29), eq(11, 6, 320, -18)], 26, 10),
    ):
        add('Sub Bass', name, (0, 0, colour, 0, 0, 1), env, filt, fx, a=sub_hit(*spec),
            vel=vel, key=7, morph=8, level=-52)
    add('Sub Bass', 'Sub - Clean Floor', (0, 0, 25, 0, 0, 1), (12, 441, 96, 123), (108, 0, 0),
        [], vel=2, key=9, morph=6)
    add('Sub Bass', 'Sub - Small Speaker', (11, 0, 52, 12, 0, 20), (7, 306, 73, 144), (280, 24, 3),
        [drive(101, 2090, -69, 44), eq(8, 31, 241, -10)], vel=13, morph=12)
    add('Sub Bass', 'Sub - Rolling Pressure', (25, 0, 66, 0, 7, 17), (21, 670, 83, 222), (193, 21, -6),
        [drive(85, 1860, -51, 38)], mod=(200, 21, 0), vel=9, motion=(5, 6, -85))
