from pathlib import Path
from base64 import b64encode
from html import escape
from art import illustration
import re
d=Path(__file__).resolve().parent
base=d.parent
page=(d/'specimen.html').read_text(encoding="utf-8")
def data(p):
    return b64encode((base/p).read_bytes()).decode('ascii')
parts={
    'STUDY':data('fonts/EbbCyrillicStudy-Regular.woff2'),
    'TTF':data('fonts/EbbCyrillicStudy-Regular.ttf'),
    'EB':data('fonts/EBGaramond-Regular.woff2'),
    'AV':data('sources/AveriaSerifLibre-Regular.ttf'),
    'STYLE':(d/'specimen.css').read_text(encoding='utf-8'),
    'SCRIPT':(d/'specimen.js').read_text(encoding='utf-8'),
    'ART':illustration(),
    'LICENSES':escape('\n\n'.join((base/'licenses'/s).read_text(encoding='utf-8') for s in ['Study-OFL.txt','EBGaramond-OFL.txt']))
}
for code,value in parts.items():
    page=page.replace('%%'+code+'%%',value)
assert not re.search('%%[A-Z]+%%',page)
(base/'index.html').write_bytes(page.encode('utf-8'))
