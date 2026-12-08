"""Conservative extraction from ISR summary tables with explicit column headings."""
import re

LABELS={'objective_rating':'Progress towards achievement of PDO',
        'implementation_rating':'Overall Implementation Progress (IP)',
        'risk_rating':'Overall Risk Rating'}
PERFORMANCE=('Highly Satisfactory','Moderately Satisfactory','Moderately Unsatisfactory','Highly Unsatisfactory','Satisfactory','Unsatisfactory')
RISK=('Substantial','Moderate','High','Low')

def clean(text):
    # Decorative PDF bullets are not ratings. Strip only known bullet characters.
    return re.sub(r'\s+',' ',re.sub(r'[\u2022\u25cf\uf06c\u25a0\u25aa]',' ',text)).strip()

def rating(text,allowed):
    t=clean(text)
    return next((v for v in allowed if t.casefold()==v.casefold()),None)

def table_candidates(pages):
    for page,text in enumerate(pages[:4],1):
        lines=[(raw,clean(raw)) for raw in text.splitlines() if clean(raw)]
        for start,(_,line) in enumerate(lines):
            if not re.fullmatch(r'(?:\d+\.\s*)?OVERALL RATINGS',line,re.I):continue
            # Header establishes column order; stop at the next numbered section.
            body=[]
            for raw,normalized in lines[start+1:]:
                if re.match(r'^\d+\.\s+[A-Z]',normalized):break
                body.append((raw,normalized))
            first=' '.join(n for _,n in body[:4])
            if not re.match(r'^(?:Name\s+)?Previous(?: Rating)?\s+Current(?: Rating)?\b',first,re.I):
                continue
            for index,(raw,line) in enumerate(body):
                for field,label in LABELS.items():
                    allowed=RISK if field=='risk_rating' else PERFORMANCE
                    # Two explicit values on one row, or a label and precisely two
                    # following standalone rating cells in row-major extraction.
                    m=re.match(r'^'+re.escape(label)+r'(?:\s*:)?(?:\s+(.*))?$',line,re.I)
                    if not m:continue
                    suffix=m[1] or ''
                    if suffix:
                        pattern='(?:'+'|'.join(map(re.escape,allowed))+')'
                        match=re.fullmatch('('+pattern+r')\s+('+pattern+')',suffix,re.I)
                        if not match:continue
                        value=rating(match[2],allowed);quote=raw.strip()
                    else:
                        if index+2>=len(body):continue
                        a,b=body[index+1:index+3]
                        if not rating(a[1],allowed) or not rating(b[1],allowed):continue
                        value=rating(b[1],allowed)
                        quote='\n'.join(x[0].strip() for x in (body[index],a,b))
                    yield {'field':field,'value':value,'page':page,'quote':quote}
