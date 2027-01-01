"""Customer PDF. Render only commercial fields from an authenticated saved snapshot."""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path

import reportlab
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit

for key, file in [('Regular', 'Vera.ttf'), ('Bold', 'VeraBd.ttf')]:
    pdfmetrics.registerFont(TTFont(key, str(Path(reportlab.__file__).parent / 'fonts' / file)))

NAVY, ORANGE, WHITE = '#102B42', '#FF8940', '#FFFFFF'
GREY, LIGHT, PALE, AMBER = '#4D6577', '#E2EAF0', '#F3F7FA', '#934608'


def dec(value):
    return Decimal(str(value))


def number(value):
    s = format(dec(value), 'f')
    return s.rstrip('0').rstrip('.') if '.' in s else s


def money(value):
    whole, fraction = format(dec(value).quantize(Decimal('.01'), rounding=ROUND_HALF_UP), 'f').split('.')
    parts = [whole[-3:]]
    whole = whole[:-3]
    while whole:
        parts.insert(0, whole[-2:])
        whole = whole[:-2]
    return ','.join(parts) + '.' + fraction


def render(record, q, totals):
    stream = BytesIO()
    c = Canvas(stream, pagesize=(595, 842))
    date = datetime.fromisoformat(record['created']) + timedelta(hours=5, minutes=30)
    ref = f"VLT-{date.year}-{record['id']:05d}"
    rows = [r for r in q['rows'] if r['qty']]
    # Never silently substitute boxes for unsupported customer names or terms.
    q = {**q, **{k: q.get(k, '').replace('₹', 'INR ') for k in ('project', 'customer', 'site', 'terms')}}
    rows = [dict(r, name=r['name'].replace('₹', 'INR ')) for r in rows]
    values = [q.get(k, '') for k in ('project', 'customer', 'site', 'terms')] + [r['name'] for r in rows]
    for v in values:
        if any(not ch.isspace() and not pdfmetrics.getFont('Regular').face.charToGlyph.get(ord(ch)) for ch in v):
            raise ValueError('Use Latin text and INR instead of unsupported characters in PDF fields.')
    missing = totals['missing']
    draft = bool(missing or not rows or not q.get('confirmed') or
                 not all(q.get(k, '').strip() for k in ('customer', 'site', 'terms')))
    label = 'DRAFT   /   FOR REVIEW ONLY' if draft else 'SCAFFOLDING HIRE'
    c.setTitle(ref + ' | Veltro rental quotation')
    c.setAuthor('Veltro Solutions LLP')

    def box(x, y, w, h, color, radius=0):
        c.setFillColor(HexColor(color))
        c.roundRect(x, 842-y-h, w, h, radius, fill=1, stroke=0)

    def text(x, y, value, size=9, bold=False, color=NAVY, right=False, width=None):
        font = 'Bold' if bold else 'Regular'
        if width:
            size = min(size, width / max(1, pdfmetrics.stringWidth(value, font, 1)))
            if size < 6:
                raise ValueError('Shorten long labels or reduce numeric precision for the PDF.')
        c.setFont(font, size)
        c.setFillColor(HexColor(color))
        (c.drawRightString if right else c.drawString)(x, 842-y, value)

    def wrap(value, width, size=9, font='Regular'):
        lines = []
        for part in value.splitlines():
            for line in simpleSplit(part, font, size, width):
                while pdfmetrics.stringWidth(line, font, size) > width:
                    n = max(1, int(len(line)*width/pdfmetrics.stringWidth(line, font, size)))
                    while n > 1 and pdfmetrics.stringWidth(line[:n], font, size) > width:
                        n -= 1
                    lines.append(line[:n])
                    line = line[n:]
                lines.append(line)
        return lines or ['—']

    def page():
        box(0, 0, 595, 84, NAVY)
        box(0, 84, 595, 3, ORANGE)
        c.saveState()
        c.translate(35, 818)
        c.scale(1, -1)
        c.setFillColor(HexColor(ORANGE))
        for points in [[(0,0),(7,0),(15,15),(23,0),(30,0),(15,26)],[(10,0),(20,0),(15,9)]]:
            p = c.beginPath()
            p.moveTo(*points[0])
            for point in points[1:]:
                p.lineTo(*point)
            p.close()
            c.drawPath(p, fill=1, stroke=0)
        c.restoreState()
        text(73, 46, 'VELTRO', 22, True, WHITE)
        text(36, 66, 'Veltro Solutions LLP   /   Scaffolding rentals', 9, False, WHITE)
        text(559, 40, 'Rental quotation', 19, True, WHITE, True)
        text(559, 63, label, 9, True, ORANGE, True)
        box(36, 795, 523, 1, ORANGE)
        text(36, 814, 'veltrorentals.com   /   ' + ref, 8, True, GREY)
        text(559, 814, ('Draft only   /   ' if draft else '') + f'Page {c.getPageNumber()}', 8, True, GREY, True)

    def next_page():
        c.showPage()
        page()
        return 108

    page()
    title = wrap(q['project'], 358, 14, 'Bold')
    if len(title) > 6:
        raise ValueError('Please shorten the project name for the PDF.')
    for i, line in enumerate(title):
        text(36, 113+i*18, line, 14, True)
    text(559, 112, ref, 10, True, NAVY, True)
    text(559, 130, date.strftime('%d %b %Y'), 9, False, GREY, True)
    y = 133+(len(title)-1)*18
    shaft_label = 'shaft' if q['shafts'] == 1 else 'shafts'
    text(36, y, f"{q['shafts']} {shaft_label}   •   {number(q['width'])} × {number(q['depth'])} m   •   {number(q['height'])} m high   •   {q['floors']} floors", 9, False, GREY, width=360)
    y += 13
    until = date + timedelta(days=q.get('validDays', 15))
    info = [(47,'PREPARED FOR',q.get('customer') or 'Pending',155),
            (214,'SITE',q.get('site') or 'Pending',143),
            (369,'HIRE PERIOD',str(q['months']) + (' month' if q['months']==1 else ' months'),74),
            (452,'VALID UNTIL','Draft only' if draft else until.strftime('%d %b %Y'),98)]
    details = [(x,k,wrap(v,w,8.5,'Bold')) for x,k,v,w in info]
    height = 32+11*max(len(lines) for _,_,lines in details)
    box(36, y, 523, height, PALE, 5)
    for x,k,lines in details:
        text(x,y+15,k,7,True,GREY)
        for i,line in enumerate(lines):
            text(x,y+30+i*11,line,8.5,True)
    y += height+23

    def schedule(y):
        text(36,y,'Material schedule',12,True)
        text(559,y,'INR   /   Per piece per month',8.5,False,GREY,True)
        box(36,y+10,523,24,NAVY,3)
        for x,v in zip([46,250,311,384,458,549],['Material','Qty','kg / pc','Total kg','Rate','Rent']):
            text(x,y+26,v,8,True,WHITE,x!=46)
        return y+34

    y = schedule(y)
    monthly = Decimal(0)
    for i,r in enumerate(rows):
        qty = r['qty'] * q['shafts']
        rate = r.get('rate')
        amount = qty * dec(rate or 0)
        monthly += amount
        lines = wrap(r['name'], 150, 8.5)
        if len(lines)>35:
            raise ValueError('Please shorten the material description for the PDF.')
        height = 14+11*len(lines)
        if y+height>765:
            y = schedule(next_page())
        if i%2:
            box(36,y,523,height,PALE)
        for k,line in enumerate(lines):
            text(46,y+16+k*11,line,8.5)
        values = [f'{qty:,}', number(r['kg']),number(dec(r['kg'])*qty),
                  'Pending' if rate is None else number(rate), 'Pending' if rate is None else money(amount)]
        for x,w,v in zip([250,311,384,458,549],[48,55,68,68,86],values):
            text(x,y+16,v,8.5,x==549,AMBER if v=='Pending' else NAVY,True,w)
        y += height
    if y+178>780:
        y=next_page()
    box(36,y,523,26,LIGHT)
    text(46,y+17,'Monthly subtotal' if not missing else 'Priced subtotal',9,True)
    for x,w,v in [(250,58,str(int(totals['pcs']))),(384,95,number(totals['weight'])),(549,130,money(monthly))]:
        text(x,y+17,v,9,True,NAVY,True,w)
    y+=40
    box(36,y,246,110,'#FFF3E6' if draft else PALE,6)
    text(47,y+18,'Review required' if draft else 'Scope of supply',10,True,AMBER if draft else NAVY)
    note = ('Pending rates are excluded from rent. Quantities and weights are included. ' if missing else '')
    if draft and q['project'].lower().startswith('sample') and any('barricade' in r['name'].lower() and r.get('rate') == 400 for r in rows):
        note += 'The INR 400 barricade rate is estimated. '
    note += ('Rates and terms are provisional. Do not accept or pay against this draft. ' if draft else 'Rental covers the listed materials only. ')
    note += 'Verify the approved BOQ and scaffold design before use.'
    for k,line in enumerate(wrap(note,220,8.2)):
        text(47,y+32+k*11,line,8.2)
    rent = monthly*q['months']
    total = dec(totals['total'])
    tax = total - rent.quantize(Decimal('.01'), rounding=ROUND_HALF_UP) - dec(q['extra']).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    for i,(key,value) in enumerate([(f"Rent × {q['months']} mo",rent),('One-time fees',q['extra']),(f"GST ({number(q['tax'])}%)",tax)]):
        text(303,y+14+i*21,key,9,False,GREY,width=108)
        text(548,y+14+i*21,money(value),9,True,NAVY,True,135)
    box(294,y+68,265,42,NAVY,5)
    text(304,y+94,'Partial total' if missing else 'Total',10,True,WHITE)
    text(548,y+94,'INR '+money(total),14,True,ORANGE,True,158)
    y+=136
    terms = wrap(q.get('terms') or 'Payment, security, transport and return conditions to be agreed in writing.',520,9)
    for i,line in enumerate(terms):
        if y>753 or (i==0 and y+35>770):
            y=next_page()
        if i==0 or y==108:
            text(36,y,'Proposed hire terms',11,True)
            box(36,y+8,523,1,LIGHT)
            y+=24
        text(36,y,line,9,False,GREY)
        y+=14
    if y+50>785:
        y=next_page()
    box(36,y+7,523,1,LIGHT)
    text(36,y+26,'Veltro Solutions LLP',10,True)
    text(559,y+26,'Unsigned draft' if draft else 'Authorised signatory',9,True,NAVY,True)
    c.save()
    return stream.getvalue(), ref + ('-DRAFT' if draft else '') + '.pdf'
