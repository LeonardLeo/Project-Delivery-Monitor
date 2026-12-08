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
        lines=[(raw,clean(raw)) for raw in text.splitlines() if clean(raw) and clean(raw).casefold()!='public disclosure authorized']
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


DATE_TOKEN=re.compile(r'\b\d{1,2}-[A-Za-z]{3}-\d{4}\b|\b\d{4}-\d{2}-\d{2}\b')

def planned_closing(layout_pages,parse_date):
    """Require the planned column of an explicitly headed operation key-date table."""
    for page,text in enumerate(layout_pages,1):
        lines=text.splitlines()
        for n,line in enumerate(lines):
            if not re.fullmatch(r'\s*(?:\d+\.\s*)?KEY DATES\s*',line,re.I):continue
            header=None
            for row in lines[n+1:n+12]:
                if re.search(r'Key Events',row,re.I) and re.search(r'\bPlanned\b',row,re.I) and re.search(r'\bActual\b',row,re.I):
                    p=re.search(r'\bPlanned\b',row,re.I).start()
                    a=re.search(r'\bActual\b',row,re.I).start()
                    if p<a and a-p>=12:header=(p,a)
                    break
            if header is None:continue
            for row in lines[n+1:]:
                if re.match(r'^\s*\d+\.\s+[A-Z]',row):break
                if not re.match(r'^\s*Operation Closing/Cancellation\b',row,re.I):continue
                p,a=header
                # Keep date start inside the planned column with small layout tolerance.
                matches=[m for m in DATE_TOKEN.finditer(row) if p-5<=m.start()<a-5]
                if len(matches)!=1:continue
                try:value=parse_date(matches[0].group())
                except ValueError:continue
                yield {'field':'closing_date','value':value,'page':page,'quote':row.strip()}


def legacy_closing(layout_pages,parse_date):
    # Older ISR cover pages identify the project-level dates explicitly.
    if not layout_pages:return
    for row in layout_pages[0].splitlines():
        m=re.fullmatch(r'\s*Original Closing Date:\s*('+DATE_TOKEN.pattern+r')\s+Revised Closing Date:\s*('+DATE_TOKEN.pattern+r')\s*',row,re.I)
        if not m:continue
        try:value=parse_date(m[2])
        except ValueError:continue
        yield {'field':'closing_date','value':value,'page':1,'quote':row.strip()}

def continued_ratings(layout_pages):
    """Use layout column positions across one page break, never across a section."""
    header=None;header_page=None;active=False
    for page,text in enumerate(layout_pages[:4],1):
        if header_page is not None and page>header_page+1:
            header=None;active=False
        for row in text.splitlines():
            line=clean(row)
            if re.fullmatch(r'(?:\d+\.\s*)?OVERALL RATINGS',line,re.I):
                active=True;header=None;header_page=page
                continue
            if re.match(r'^\d+\.\s+[A-Z]',line):
                active=False;header=None
            if not active:continue
            match=re.search(r'\bPrevious(?: Rating)?\b',row,re.I)
            current=re.search(r'\bCurrent(?: Rating)?\b',row,re.I)
            if match and current and match.start()<current.start() and current.start()-match.start()>=12 and clean(row[:match.start()]).casefold()=='name':
                header=(match.start(),current.start());header_page=page
                continue
            if header is None:continue
            previous,current=header
            for field,label in LABELS.items():
                if not re.match(r'^\s*'+re.escape(label)+r'\s+',row,re.I):continue
                # Columns are left-aligned in the extracted layout, with a small
                # alignment tolerance. Require a previous value or explicit dash.
                before=clean(row[previous-5:current-5]);after=clean(row[current-5:])
                allowed=RISK if field=='risk_rating' else PERFORMANCE
                value=rating(after,allowed)
                if value and (rating(before,allowed) or before in ('--','-','—','–')):
                    yield {'field':field,'value':value,'page':page,'quote':row.strip()}

def continued_closing(layout_pages,parse_date):
    active=False;section_page=None;header=None
    for page,text in enumerate(layout_pages,1):
        if section_page is not None and page>section_page+1:active=False;header=None
        for row in text.splitlines():
            line=clean(row)
            if re.fullmatch(r'(?:\d+\.\s*)?KEY DATES',line,re.I):
                active=True;section_page=page;header=None;continue
            if re.match(r'^\d+\.\s+[A-Z]',line):active=False;header=None
            if not active:continue
            p=re.search(r'\bPlanned\b',row,re.I);a=re.search(r'\bActual\b',row,re.I)
            if re.search(r'Key Events',row,re.I) and p and a and a.start()-p.start()>=12:
                header=(p.start(),a.start());continue
            if header is None or not re.match(r'^\s*Operation Closing/Cancellation\b',row,re.I):continue
            lo,hi=header
            matches=[m for m in DATE_TOKEN.finditer(row) if lo-5<=m.start()<hi-5]
            if len(matches)!=1:continue
            try:value=parse_date(matches[0].group())
            except ValueError:continue
            yield {'field':'closing_date','value':value,'page':page,'quote':row.strip()}
