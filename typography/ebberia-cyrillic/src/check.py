"""Offline proof checks. With an optional CSV directory, show only a count."""
import base64
from fontTools.pens.recordingPen import DecomposingRecordingPen
import csv
from pathlib import Path
import re
import sys
import pathops
from fontTools.ttLib import TTFont

root=Path(__file__).resolve().parents[1]
alphabet='АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ'
letters=alphabet+alphabet.lower()

def paths(font, mapping):
    outlines={}
    gs=font.getGlyphSet()
    for c in letters:
        p=pathops.Path()
        gs[mapping[ord(c)]].draw(p.getPen())
        assert abs(p.area)>5000
        outlines[c]=p
    return outlines

def kern_map(font):
    # Read every horizontal subtable. Additive/overriding duplicates would
    # require different shaping logic, so do not silently flatten them.
    result = {}
    for table in font['kern'].kernTables:
        assert table.format == 0 and table.coverage == 1
        assert 14 + 6 * len(table.kernTable) <= 65535
        assert result.keys().isdisjoint(table.kernTable)
        result.update(table.kernTable)
    return result


def outline(gs, name):
    recording = DecomposingRecordingPen(gs)
    gs[name].draw(recording)
    return recording.value


def verify_faces(font, web, original):
    chars = font.getBestCmap()
    assert chars == web.getBestCmap()
    assert font['hmtx'].metrics == web['hmtx'].metrics
    assert font['head'].unitsPerEm == web['head'].unitsPerEm == original['head'].unitsPerEm
    assert font.getGlyphOrder() == web.getGlyphOrder()
    gs, browser = font.getGlyphSet(), web.getGlyphSet()
    for name in font.getGlyphOrder():
        assert outline(gs, name) == outline(browser, name)
    pairs = kern_map(font)
    assert pairs == kern_map(web)
    old = original.getBestCmap()
    originals = set(old.values())
    assert originals.isdisjoint({chars[ord(c)] for c in letters + 'Үү'})
    for cp, name in old.items():
        assert chars[cp] == name
        assert font['hmtx'][name] == original['hmtx'][name]
    assert {pair: v for pair, v in pairs.items()
            if pair[0] in originals and pair[1] in originals} == {
                pair: v for pair, v in kern_map(original).items()
                if pair[0] in originals and pair[1] in originals}
    return pairs


def proof():
    file=root/'fonts/EbbCyrillicStudy-Regular.ttf'
    font=TTFont(file)
    web=TTFont(file.with_suffix('.woff2'))
    mapping=font.getBestCmap()
    original=TTFont(root/'sources/AveriaSerifLibre-Regular.ttf')
    kern=verify_faces(font,web,original)
    assert len({mapping[ord(c)] for c in letters})==66
    assert all(ord(c) in mapping for c in letters+'Үү́…«»—0123456789№')
    assert font['name'].getDebugName(1)=='Ebb Cyrillic Study'
    assert font['OS/2'].usWinAscent>=font['head'].yMax
    assert font['OS/2'].usWinDescent>=-font['head'].yMin
    outlines=paths(font,mapping)
    widths=font['hmtx'].metrics
    clashes=0
    for a in letters:
        for b in letters:
            ga,gb=mapping[ord(a)],mapping[ord(b)]
            pos=widths[ga][0]+kern.get((ga,gb),0)
            if outlines[a].bounds[2]<=pos+outlines[b].bounds[0]:
                continue
            right=outlines[b].transform(1,0,0,1,pos,0)
            ink=pathops.op(outlines[a],right,pathops.PathOp.INTERSECTION)
            if abs(ink.area)>0:
                clashes+=1
    print('letters',len(letters),'pairs',len(letters)**2,'overlaps',clashes)
    assert clashes==0
    page=(root/'index.html').read_text(encoding='utf-8')
    assert all(base64.b64encode(f.read_bytes()).decode('ascii') in page
               for f in (file,file.with_suffix('.woff2'),root/'fonts/EBGaramond-Regular.woff2',
                         root/'sources/AveriaSerifLibre-Regular.ttf'))
    assert "connect-src 'none'" in page and '%%STYLE%%' not in page
    if len(sys.argv)>1:
        files=sorted(Path(sys.argv[1]).glob('*.csv'))
        assert len(files)==12
        used=set()
        count=0
        for f in files:
            with f.open(encoding='utf-8-sig',newline='') as fp:
                data=csv.reader(fp)
                assert next(data)[-1]=='RU'
                for row in data:
                    used.update(map(ord,re.sub(r'<[^>]*>|\{[^}]*\}','',row[-1])))
                    count+=1
        used-=set(map(ord,'\n\r\t'))
        print('rows',count,'codes',len(used),'missing',len(used-set(mapping)))
        assert used.issubset(mapping)
    print('OK')

if __name__=='__main__':
    try:
        if not __debug__: raise RuntimeError
        proof()
    except Exception:
        print('Check failed')
        sys.exit(1)
