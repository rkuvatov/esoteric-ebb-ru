"""An original pen-and-ink landscape for the specimen masthead."""
import math
from random import Random

def illustration():
    rand=Random(72)
    r=rand.uniform
    parts=[]
    draw=parts.append
    draw('''<svg viewBox="0 0 760 270" preserveAspectRatio="xMaxYMid slice" class="view" aria-hidden="true">
    <defs>
      <linearGradient id="tint"><stop stop-color="#122f2b"/><stop offset="0.5" stop-color="#183d37"/><stop offset="1" stop-color="#12332f"/></linearGradient>
      <linearGradient id="fade"><stop stop-color="#122f2b"/><stop offset="1" stop-color="#122f2b" stop-opacity="0"/></linearGradient>
      <linearGradient id="goldDisc" x2="0" y2="1"><stop stop-color="#f8d592"/><stop offset="1" stop-color="#d47c44"/></linearGradient>
      <path id="spark" d="M0 -9 Q1 -1 6 0 Q1 1 0 9 Q-1 1 -6 0 Q-1 -1 0 -9Z"/>
    </defs><rect width="760" height="270" fill="url(#tint)"/>''')
    for _ in range(125):
        x,y=r(75,757),r(8,175)
        draw(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r(.25,.97):.2f}" fill="#f3e3b8" opacity="{r(.18,.84):.2f}"/>')
    for x,y,s in [(186,104,.6),(304,42,.8),(584,65,.66),(672,33,1.1),(235,145,.6),(355,77,.53),(646,102,.4),(559,24,.4),(711,75,.3)]:
        draw(f'<use href="#spark" transform="translate({x} {y}) scale({s})" fill="#f6da9c"/>')
    draw('<g transform="translate(463 123)">')
    for radius,opacity in [(145,.28),(142,.22),(105,.3),(67,.54),(63,.7)]:
        draw(f'<circle r="{radius}" fill="none" stroke="#f0c47f" opacity="{opacity}" stroke-width=".75"/>')
    for i in range(160):
        ang=i*360/160
        length=134 if i%20==0 else r(94,117) if i%5==0 else r(73,96)
        w=1.6 if i%5==0 else .7
        draw(f'<path d="M0 -70 L{w:.1f} -74 L0 -{length:.1f} L-{w:.1f} -74Z" fill="#edc586" transform="rotate({ang})" opacity="{r(.55,.96):.2f}"/>')
    draw('<circle r="57" fill="url(#goldDisc)" stroke="#ffdda0" stroke-width="1.25"/>')
    for y in range(-39,56,4):
        k=math.sqrt(57*57-y*y)
        draw(f'<path d="M{-k:.2f} {y}h{k*2:.2f}" stroke="#b87445" opacity=".44" stroke-width="{(y+48)*.012:.2f}"/>')
    draw('</g>')
    def terrain(points,fill,line,hatch=5):
        edge=[]
        for (x,y),(xx,yy) in zip(points,points[1:]):
            n=max(1,int((xx-x)/3))
            edge.extend([(round(x+(xx-x)*j/n,1),round(y+(yy-y)*j/n+r(-1.6,1.6),1)) for j in range(n)])
        edge.append(points[-1])
        d='M'+' '.join(f'{x} {y}' for x,y in edge)
        draw(f'<path d="{d} V280 H{points[0][0]}Z" fill="{fill}" stroke="none"/><path d="{d}" fill="none" stroke="{line}" stroke-width="1"/>')
        for q in range(hatch):
            pts=' '.join(f'{round(x+q*2,1)} {round(y+q*3+4+1.6*math.sin(x/22+q/2),1)}' for x,y in edge)
            draw(f'<path d="M{pts}" stroke="{line}" opacity=".28" stroke-width=".86" fill="none"/>')
    terrain([(0,193),(246,154),(274,160),(313,131),(328,139),(369,109),(404,134),(421,130),(471,163),(510,138),(547,149),(587,119),(601,123),(637,93),(760,163)],'#385c4d','#a0ab7e',6)
    terrain([(0,186),(260,172),(333,148),(356,160),(379,175),(407,171),(487,187),(572,159),(626,162),(685,127),(760,151)],'#22483f','#899e75',5)
    # Winding river with horizontal glints.
    river='M428 184 Q582 185 481 205 T518 231 Q603 241 525 277 L382 277 Q566 249 447 226 Q352 209 461 201 Q553 189 428 184Z'
    draw(f'<clipPath id="stream"><path d="{river}"/></clipPath><path d="{river}" fill="#e0b56d"/><g clip-path="url(#stream)">')
    for y in range(189,268,3):
        x=469+math.sin(y*.19)*14
        draw(f'<path d="M{x-r(35,81):.1f} {y} h{r(67,134):.1f}" stroke="#254b40" stroke-width="{r(.4,1.2):.1f}"/>')
    draw('</g>')
    def evergreen(x,y,h,ink):
        ratio=r(.14,.24)
        side=[(0,-h)]
        for i in range(1,13):
            t=i/13
            side.extend([(h*ratio*(.13+t)*r(.74,1.18),h*(-1+t)),(h*ratio*t*.45,h*(-1+t*.9))])
        pts=side+[(1,0),(-1,0)]+[(-u,v+u*.16) for u,v in reversed(side)]
        path=' '.join(f'{round(x+u,1)} {round(y+v,1)}' for u,v in pts)
        draw(f'<path d="M{path}Z" fill="{ink}"/>')
    for x in range(120,762,5):
        if 388<x<560:continue
        y=207-abs(470-x)*.12+7*math.sin(x/36)
        evergreen(x,y,r(6,23),'#183930')
    terrain([(0,202),(269,169),(375,185),(419,205),(393,217),(353,218),(313,224),(0,217)],'#153b31','#638368',4)
    terrain([(566,202),(643,166),(702,173),(760,161)],'#133a31','#788b64',4)
    draw('<path d="M760 184 L621 185 Q557 193 498 218 Q537 224 590 223 L760 238Z" fill="#133a31"/>')
    for x in range(10,765,11):
        if 352<x<591:continue
        h=abs(x-474)*r(.04,.44)
        evergreen(x,252-abs(x-488)*.12+13*math.cos(x/33),h,'#0e2b26')
    for x,y,h in [(712,244,198),(663,250,134),(623,257,105),(308,247,107),(337,255,86),(204,244,126),(263,230,63)]:
        evergreen(x,y,h,'#0b2723')
    draw('<path fill="#0b2723" d="M0 178 Q234 181 298 215 T438 247 L381 270 H0Z M760 211 Q670 192 524 270 H760Z"/>')
    draw('<rect width="342" height="270" fill="url(#fade)"/></svg>')
    return ''.join(parts)
