"""Build the independent Cyrillic study. All paths below use y-up coordinates."""
from copy import deepcopy
from pathlib import Path
from functools import reduce
from fontTools.ttLib import TTFont
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.svgLib.path import parse_path
from fontTools.varLib.instancer import instantiateVariableFont
import pathops

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'fonts'
OUT.mkdir(exist_ok=True)
font = TTFont(ROOT / 'sources/AveriaSerifLibre-Regular.ttf', recalcTimestamp=False)
order = font.getGlyphOrder().copy()
mapping = dict(font.getBestCmap())
scale = font['head'].unitsPerEm / 1000
assert scale == 2.048
em = lambda v: round(v * scale)
ALPHABET = 'АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ'
K = pathops.PathOp

def shape(cmd):
    p = pathops.Path()
    parse_path(cmd, p.getPen())
    return p

def together(*parts):
    return reduce(lambda a,b: pathops.op(a,b,K.UNION), parts)

def cut(a,*holes):
    return pathops.op(a,together(*holes),K.DIFFERENCE)

def shift(p, dx=0, dy=0, sx=1, sy=1):
    return p.transform(sx,0,0,sy,dx,dy)

def oval(cx,cy,rx,ry):
    return shape(f'M{cx-rx} {cy} C{cx-rx} {cy+ry*.69} {cx-rx*.59} {cy+ry} {cx} {cy+ry} '
                 f'C{cx+rx*.66} {cy+ry} {cx+rx} {cy+ry*.61} {cx+rx} {cy} '
                 f'C{cx+rx} {cy-ry*.63} {cx+rx*.54} {cy-ry} {cx} {cy-ry} '
                 f'C{cx-rx*.61} {cy-ry} {cx-rx} {cy-ry*.52} {cx-rx} {cy}Z')

def latin(c):
    pen = pathops.Path()
    font.getGlyphSet()[mapping[ord(c)]].draw(pen.getPen())
    return shift(pen,sx=1/scale,sy=1/scale)

def put(c,p,margin=42,right=None,width=None):
    if not isinstance(margin,tuple):
        margin=(margin,margin if right is None else right)
    left, right=margin
    p=pathops.simplify(p,clockwise=True)
    lo,_,hi,_=p.bounds
    p=shift(p,left-lo)
    dest=TTGlyphPen(None)
    p.draw(TransformPen(Cu2QuPen(dest,1.25,reverse_direction=False),(scale,0,0,scale,0,0)))
    glyph=dest.glyph()
    glyph.recalcBounds(font['glyf'])
    key=f'uni{ord(c):04X}'
    assert ord(c) not in mapping
    font['glyf'][key]=glyph
    font['hmtx'][key]=(em(hi-lo+left+right if width is None else width),glyph.xMin)
    order.append(key)
    mapping[ord(c)]=key

def map_to(c,other):
    mapping[ord(c)]=mapping[ord(other)]

# A Cyrillic kern pair must never overwrite a Latin pair. Keep independent
# glyph IDs even when the outlines and advances are intentionally identical.
shared = {}
for ru,en in zip('АВЕКМНОРСТХаеорсухҮ','ABEKMHOPCTXaeopcyxY',strict=True):
    source = mapping[ord(en)]
    key = f'uni{ord(ru):04X}'
    font['glyf'][key] = deepcopy(font['glyf'][source])
    font['hmtx'][key] = font['hmtx'][source]
    order.append(key)
    mapping[ord(ru)] = key
    shared[source] = key

def mark(c,source,p):
    base=mapping[ord(source)]
    width=font['hmtx'][base][0]/scale
    a=latin(source)
    put(c,together(a,shift(p,width/2)),a.bounds[0],width=width)
for y,c in ((797,'Е'),(606,'е')):
    mark('Ё' if c=='Е' else 'ё',c,together(oval(-102,y,57,57),oval(103,y+2,57,58)))

# Flared ends compensate for the rounded shoulders of the shared capitals.
# Draw at 680 units, then optically correct the lower case separately.
def stem(x,weight=119,top=True,bottom=True):
    w=weight/2
    head = (f'C{-w-3} 646 {-w-64} 626 {-w-63} 658 Q{-w-63} 681 {-w+5} 679 '
            f'C{-w+44} 677 {w-23} 679 {w+25} 680 Q{w+74} 681 {w+64} 654 '
            f'C{w+57} 633 {w} 637 {w} 578') if top else f'L{-w} 675 L{w} 675 L{w} 578'
    foot = (f'C{w+2} 39 {w+65} 50 {w+63} 20 Q{w+61} -4 {w-6} 0 '
            f'C{w-40} 3 {-w+23} 2 {-w-22} 0 Q{-w-73} -3 {-w-61} 26 '
            f'C{-w-54} 46 {-w} 44 {-w} 100') if bottom else f'L{w} 5 L{-w} 5 L{-w} 100'
    return shift(shape(f'M{-w} 100 Q{-w-2} 360 {-w} 580 {head} Q{w-3} 327 {w} 100 {foot} Z'),x)

def bar(a,b,y,w=69):
    return shape(f'M{a} {y} Q{(a+b)/2} {y+5} {b} {y} L{b} {y+w} Q{(a+b)/2} {y+w-4} {a} {y+w}Z')

def tail(x):
    return shift(shape('M-80 65 C-34 61 5 88 4 38 L1 -119 C0 -171 -45 -175 -57 -119 C-84 -4 -97 -3 -181 0 L-179 51 Z'),x)

def arch(desc):
    # The left diagonal stands back from the right stem.
    left=shape('M30 41 C31 81 110 56 160 204 C197 316 200 481 203 554 C207 654 126 616 131 662 Q135 684 202 678 L348 678 L348 606 L314 605 Q281 605 278 548 C266 338 249 148 193 58 C160 3 114 -14 70 -8 Q29 -4 30 41Z')
    if desc:
        left=shape('M55 29 C153 143 182 359 188 536 C195 651 116 618 117 657 Q116 681 163 679 L337 678 L337 603 C285 605 268 607 266 549 C257 360 224 155 150 40Z')
    return left

def ribbon(small):
    return shape('M138 137 Q276 340 541 616 L551 512 Q376 291 139 39Z' if not small else
                 'M138 165 Q276 346 541 618 L551 491 Q376 292 139 30Z')

for small in (False,True):
    w=135 if small else 117
    def add(c,photo,space=45,rx=.794,ry=.688):
        if small:
            space=tuple(round(k*.82) for k in space) if isinstance(space,tuple) else round(space*.82)
            put(c.lower(),shift(photo,sx=rx,sy=ry),space)
        else:
            put(c,photo,space)
    def S(x,top=True,bottom=True):
        return stem(x,w,top,bottom)
    h=84 if small else 69
    # Tapered crossbeam, solid shoulders.
    beam=shape(f'M95 {680-h} L95 679 Q310 676 571 679 L571 {680-h} Q363 {686-h} 95 {680-h}Z')
    add('П',together(S(138),S(539),beam))
    if small:
        add('Н',together(S(138),S(539),bar(148,539,304,87)),rx=.80)
    basic=together(S(138),S(539),ribbon(small))
    add('И',basic,rx=.82)
    breve=shape('M182 840 C166 900 238 907 258 847 C280 778 391 777 416 848 C436 903 514 905 494 837 C461 719 225 717 182 840Z')
    if small:
        add('Й',together(basic,shift(breve,-62,-85,1.19,1.18)),rx=.82)
    else:
        add('Й',together(basic,breve))
    add('Г',together(S(145),shape(f'M136 {680-h} L145 679 Q376 673 478 685 C520 690 525 675 530 637 L538 550 C542 501 500 501 479 542 C447 {688-h} 404 {680-h} 276 {680-h}Z')),(45,25),rx=.81)
    if small:
        add('Т',together(S(325,False),shape('M44 648 Q46 687 94 681 Q327 674 558 681 C592 682 607 674 608 640 L612 535 C613 491 572 485 556 529 C534 596 506 601 407 601 L248 601 C146 601 120 593 98 529 C82 484 37 489 38 533Z')),24,rx=.79)
        add('М',latin('M'),34,rx=.873)
        add('К',latin('K'),33,rx=.836)
        add('В',latin('B'),(44,40),rx=.82)
    add('Л',together(arch(False),S(526),bar(306,540,680-h,h)),(26,44),rx=.818)
    add('Д',together(arch(True),S(508,True,False),bar(316,523,680-h,h),
                     bar(35,648,0,h),tail(656),shift(tail(0),16,0,-1,1)),(30,30),rx=.84)
    add('Ц',together(S(141,True,False),S(528,True,False),bar(86,570,0,h),tail(694)),(46,27),rx=.81)
    for c in ('Ш','Щ'):
        pillars=together(S(133,True,False),S(461,True,False),S(791,True,False),bar(80,842,0,h))
        finish=tail(948) if c=='Щ' else shift(shape('M0 70 Q37 68 48 36 Q53 -1 0 0 L-52 3 L-50 67Z'),841)
        add(c,together(pillars,finish),(44,35),rx=.819)
    bowl=shape('M71 389 C397 410 555 363 555 205 C555 22 397 -9 83 1Z')
    hole=shape('M173 297 Q168 332 227 330 C370 330 424 297 424 201 C424 113 368 63 251 66 Q174 63 174 104Z')
    if small: hole=shift(hole,14,10,.952,.943)
    soft=cut(together(bowl,S(122,True,False)),hole)
    add('Ь',soft,(44,38),rx=.8)
    hard=together(soft,shape('M-148 643 Q-150 683 -111 681 L91 679 L95 604 C-24 610 -49 600 -85 524 C-102 481 -146 492 -147 535Z'))
    add('Ъ',hard,(25,38),rx=.819)
    add('Ы',together(soft,S(722)),(44,44),rx=.812)
    add('Ч',together(S(531),shape('M2 660 Q2 683 58 679 L222 680 Q270 680 255 651 C244 632 190 651 190 567 L190 437 C190 331 281 288 495 354 L495 285 C191 198 65 277 65 430 L65 566 C65 643 2 625 2 660Z')),rx=.817)
    add('Ж',together(S(479),shift(shape('M-42 327 C-45 432 -151 465 -213 584 Q-249 661 -299 675 Q-377 698 -421 678 Q-455 658 -407 638 C-297 591 -287 417 -149 368 C-300 330 -300 112 -443 48 Q-520 8 -427 -3 C-197 -30 -269 249 -46 294Z'),479),
                    shift(shape('M-42 327 C-45 432 -151 465 -213 584 Q-249 661 -299 675 Q-377 698 -421 678 Q-455 658 -407 638 C-297 591 -287 417 -149 368 C-300 330 -300 112 -443 48 Q-520 8 -427 -3 C-197 -30 -269 249 -46 294Z'),479,0,-1,1)),31,rx=.798)
    add('Я',shift(latin('R'),660,0,-1,1),(24,49),rx=.842)
    z=shape('M87 620 C140 673 228 695 315 691 C437 688 540 636 540 532 C540 436 460 386 385 365 C512 354 584 276 580 184 C575 57 454 -9 295 -11 C179 -13 46 20 44 106 C42 172 110 194 147 138 C203 49 261 48 314 53 C404 60 459 116 450 196 C440 288 390 315 240 316 C176 311 175 379 236 381 C352 389 416 417 415 519 C413 639 224 682 145 551 C104 481 47 507 87 620Z')
    add('З',z,(40,40),rx=.81,ry=.696)
    # The inward stroke is deeper than a mirrored C to remain readable at 22 px.
    eh=shift(latin('C'),680,0,-1,1)
    add('Э',together(eh,shape('M198 362 Q204 407 245 379 C302 336 425 399 530 389 L526 316 C390 314 332 261 233 299 Q186 317 198 362Z')),(32,46),rx=.81,ry=.688)
    yy=shift(latin('O'),266,0,.92,1)
    add('Ю',together(S(135),yy,bar(160,396,305,h)),(44,42),rx=.814)
    if small:
        # Both ascender and descender extend past the bowl.
        eye=shift(latin('o'),0,0,.86,1)
        core=shift(stem(0,104),371,-201,1,1.336)
        put('ф',together(eye,core,shift(eye,262)),37)
    else:
        core=shift(stem(0,119),398,-30,1,1.105)
        outer=oval(397,340,380,250)
        inner=oval(397,341,254,182)
        put('Ф',together(cut(outer,inner),core),43)

put('Б',together(shift(cut(together(bowl,stem(121,117,True,False)),shape('M176 296 Q168 332 227 330 C370 330 424 297 424 201 C424 113 368 63 251 66 Q174 63 174 104Z')),0,0,1.018,1),
                 shape('M101 675 C260 674 417 674 475 689 Q528 704 511 653 L481 562 Q461 503 424 560 C397 612 381 614 106 602Z')),(48,39))
put('б',together(latin('o'),shape('M42 219 C30 512 88 630 324 675 Q422 694 436 727 C455 763 489 752 484 692 C478 617 426 592 310 581 C175 568 118 514 113 378 L121 312 Z')),42)
put('У',shape('M31 655 Q31 682 96 679 L259 680 C320 681 330 651 287 634 C229 612 281 523 399 268 C518 524 560 618 496 634 Q442 650 484 679 Q570 678 666 679 Q735 671 664 626 C625 602 559 467 402 160 C329 17 264 -23 154 -12 C77 -6 22 66 66 122 C106 167 144 129 164 93 C193 30 277 42 326 166 C247 310 134 584 67 621 Q31 636 31 655Z'),26)
put('ү',together(cut(shift(latin('Y'),0,0,.802,.698),bar(-20,760,-20,108)),shift(stem(0,99,False),270,-218,1,.527)),30)
for c,source in zip('ĀĪŌ','AIO'):
    mark(c,source,shape('M-126 774 Q-149 820 -111 828 L116 829 Q150 827 137 773 Q135 758 100 761 L-97 760 Q-122 759 -126 774Z'))
for c,source in zip('ćś','cs'):
    mark(c,source,shape('M-55 546 C-63 571 -4 695 29 703 C70 723 123 685 83 651 Q-28 519 -55 546Z'))
mark('ę','e',shape('M31 34 C-117 -111 7 -242 150 -145 Q184 -107 146 -115 C47 -145 10 -77 106 17Z'))
put('№',together(latin('N'),shift(latin('o'),743,239,.58,.61),bar(768,1034,146,52)),44)
put('\u0301',shape('M0 549 C-9 561 49 687 92 708 Q169 731 150 666 Q45 508 0 549Z'),-292,width=0)
put('\u0308',together(oval(-100,604,54,55),oval(100,604,54,55)),-421,width=0)
put('\u0306',shift(breve,0,11,.83,.76),-430,width=0)
for c in '\u200b\u200c\u200d\ufeff':
    key='uni%04X'%ord(c)
    font['glyf'][key]=TTGlyphPen(None).glyph()
    font['hmtx'][key]=(0,0)
    order.append(key)
    mapping[ord(c)]=key
for c,d in (('‑','-'),('‐','-'),(' ',' '),(' ',' '),(' ',' ')):
    if ord(c) not in mapping: map_to(c,d)
assert not set(map(ord,ALPHABET+ALPHABET.lower()))-mapping.keys()
font.setGlyphOrder(order)
for table in font['cmap'].tables:
    if table.isUnicode():
        table.cmap.update(mapping)

# Extend the existing TrueType pairs rather than replacing Latin spacing.
# The base already has two format-0 subtables close to the length limit.
# Add only new glyph combinations in a separate, disjoint subtable.
tables = font['kern'].kernTables
extension = deepcopy(tables[-1])
extension.kernTable = kern = {}
for table in tables:
    for (a, b), distance in table.kernTable.items():
        if a in shared:
            kern[shared[a], b] = distance
        if b in shared:
            kern[a, shared[b]] = distance
        if a in shared and b in shared:
            kern[shared[a], shared[b]] = distance
tables.append(extension)
for left,right,k in [
    ('Т','аеорсуяё',-66),('Т','дл',-43),('Т','А',-46),('Т','ОСЭ',-21),
    ('Г','А',-64),('Г','оерсауяё',-75),('Г','дл',-45),('Г','ОС',-29),
    ('У','А',-55),('У','еоясдлё',-47),('У','а',-36),('У','чпцшнв',-23),
    ('А','ТУ',-53),('А','Ч',-32),('А','ОС',-20),('А','у',-17),('А','т',-23),
    ('Р','А',-53),('Р','оеда',-21),('К','ОСеоё',-22),('ЖХ','ОСеоё',-16),
    ('Л','я',-5),('ЬЪ','ТУ',-44),('ФО','А',-15),('Д','о',-10),
    ('г','оаесё',-23),('г','дл',-29),('у','адл',-18),('т','еоёс',-17),
    ('т','лда',-18),('оесё','у',-12),('кхж','оеёс',-14),('оёе','жх',-8),
    ('ь','у',-18),('ь','т',-24),('ГТУ','.,',-83),('гту','.,',-33),
    ('ГТ','«',-34),('У','«',-24),('Л','т',-12)
]:
    for l in left:
        for r in right:
            kern[mapping[ord(l)],mapping[ord(r)]]=em(k)
assert 14 + len(kern) * 6 <= 65535
names=font['name']
for i,value in {
    1:'Ebb Cyrillic Study',2:'Regular',3:'0.102;ECS;EbbCyrillicStudy-Regular',
    4:'Ebb Cyrillic Study Regular',5:'Version 0.102',6:'EbbCyrillicStudy-Regular',
    10:'Independent Cyrillic study. Based on Averia Serif Libre by Dan Sayers. Unofficial.',
}.items():
    names.removeNames(nameID=i)
    for platform,encoding,lang in [(3,1,1033),(1,0,0)]:
        names.setName(value,i,platform,encoding,lang)
if 'FFTM' in font: del font['FFTM']
font['head'].fontRevision=.102
font['head'].modified=3880828800
font['OS/2'].recalcUnicodeRanges(font)
font['OS/2'].recalcCodePageRanges(font)
font['OS/2'].usLastCharIndex=max(mapping)
font['OS/2'].usWinAscent=max(font['OS/2'].usWinAscent,em(905))
font['OS/2'].usWinDescent=max(font['OS/2'].usWinDescent,em(250))
font['hhea'].ascent=font['OS/2'].usWinAscent
font['hhea'].descent=-font['OS/2'].usWinDescent
font['OS/2'].sTypoAscender=em(882)
font['OS/2'].sTypoDescender=-em(242)
font['OS/2'].sTypoLineGap=0
font.save(OUT/'EbbCyrillicStudy-Regular.ttf')
font.flavor='woff2'
font.save(OUT/'EbbCyrillicStudy-Regular.woff2')
garamond=TTFont(ROOT/'sources/EBGaramond-variable.ttf',recalcTimestamp=False)
reference=instantiateVariableFont(garamond,{'wght':400},inplace=True)
reference.flavor='woff2'
reference.save(OUT/'EBGaramond-Regular.woff2')
print('OK',len(mapping),len(kern))
