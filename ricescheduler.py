#!/usr/bin/env python3

import re, sys, urllib.request
import arrow # http://crsmithdev.com/arrow/
import pypandoc # https://github.com/bebraw/pypandoc
import holidays
from bs4 import BeautifulSoup
from itertools import cycle

HOLIDAYS=holidays.US()

def locale():
    return arrow.locales.get_locale('en-us')

def regex(keyword):
    return re.compile('(.*)' + keyword + '(.*)', re.DOTALL)

def make_url(semester, year): 
    ''' Takes semester and year as strings, returns url to calendar '''
    baseurl = 'https://registrar.rice.edu/calendars/'
    url = baseurl + semester.lower() + '-semester-' + year
    return url

def date_formats():
    ''' based on Arrow string formats at http://crsmithdev.com/arrow/#tokens '''
    date_formats = [('Tuesday, January 12, 2016', 'dddd, MMMM D, YYYY'),
            ('Tuesday, January 12', 'dddd, MMMM D'),
            ('Tue., Jan. 12, 2016', 'ddd., MMM. D, YYYY'),
            ('Tue., Jan. 12', 'ddd., MMM. D'),
            ('January 12, 2016', 'MMMM D, YYYY'),
            ('January 12', 'MMMM D'),
            ('Jan. 12', 'MMM. D'),
            ('January 12 (Tuesday)', 'MMMM D (dddd)'),
            ('1/12', 'M/D'),
            ('01/12', 'MM/DD'),
            ('2016-01-12', 'YYYY-MM-DD')]
    return date_formats

def fetch_registrar_table(url):
    ''' Get academic calendar table from registrar website '''
    headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.5",
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req) as response:
        html = response.read().decode('utf-8')
    soup = BeautifulSoup(html, 'html.parser')
    return soup.find('table')

def range_of_days(start, end):
    return arrow.Arrow.range('day', start, end)

def clean_cell(td):
    ''' Normalize whitespace in a registrar table cell. '''
    if td is None:
        return ""
    if isinstance(td, bytes):
        td = td.decode("utf-8", errors="replace")
    elif not isinstance(td, str):
        td = str(td)
    return re.sub(r"\s+", " ", td).strip()

MONTH_MAP = {
   'jan': 1, 'january': 1,
   'feb': 2, 'february': 2,
   'mar': 3, 'march': 3,
   'apr': 4, 'april': 4,
   'may': 5,
   'jun': 6, 'june': 6,
   'jul': 7, 'july': 7,
   'aug': 8, 'august': 8,
   'sep': 9, 'sept': 9, 'september': 9,
   'oct': 10, 'october': 10,
   'nov': 11, 'november': 11,
   'dec': 12, 'december': 12,
}   

def extract_months(td):
    matches = re.findall(r"[A-Za-z]+\.?", td)
    months = []
    for token in matches:
        key = token.lower().rstrip(".")
        num = MONTH_MAP.get(key)
        if num is not None and num not in months:
            months.append(num)
    return months

def parse_td_for_dates(td):
    ''' Get date or date range as lists from cell in registrar's table '''
    cell = clean_cell(td)

    ms = extract_months(cell)

    numbers = re.findall(r'\d+', cell)
    ds = [int(d) for d in numbers if 1 <= len(d) <= 2]
    ys = [int(y) for y in numbers if len(y) == 4]

    dates = zip(cycle(ms), ds) if len(ds) > len(ms) else zip(ms, ds)
    dates = [arrow.get(ys[0], md[0], md[1]) for md in dates]
    
    if len(dates) > 1:
        return range_of_days(dates[0], dates[1])
    else:
        return dates

def parse_registrar_table(table):
    ''' Parse registrar table and return first, last, cancelled days of class as lists '''
    no_classes = []
    for row in table.findAll('tr'):
        cells = row.findAll('td')
        if len(cells) > 1:
           try:
               days = clean_cell(cells[0].get_text())
           except:
               pass
           try:
               description = cells[1].get_text()
           except:
               pass
           if re.findall(r'FIRST DAY OF CLASSES', description, re.IGNORECASE):
               first_day = parse_td_for_dates(days)
           if re.findall(r'LAST DAY OF CLASSES', description, re.IGNORECASE):
               last_day = parse_td_for_dates(days)
           for date in parse_td_for_dates(days):
               if re.findall(r'NO SCHEDULED CLASSES', description, re.IGNORECASE):
                   no_classes.append(date)
    return first_day, last_day, no_classes

def sorted_classes(weekdays, first_day, last_day, no_classes):
    ''' Take class meetings as list of day names, return lists of Arrow objects '''
    semester = range_of_days(first_day[0], last_day[0])
    possible_classes = [d for d in semester if locale().day_name(d.isoweekday()) in weekdays]
    return possible_classes, no_classes

def schedule(possible_classes, no_classes, show_no=None, fmt=None, show_hol=None):
    ''' Take lists of Arrow objects, return list of course meetings as strings '''
    course = []
    cholidays = [d for d in possible_classes if d.date() in HOLIDAYS]
    date_format = fmt if fmt else 'dddd, MMMM D, YYYY'

    for d in possible_classes:
        if d not in no_classes:
           if show_hol and d in cholidays:
               course.append(d.format(date_format) + ' - ' + HOLIDAYS.get(d.date()))
           else:
               course.append(d.format(date_format))
        elif show_no:
           if show_hol and d in cholidays:
               course.append(d.format(date_format) + ' - ' + HOLIDAYS.get(d.date()) + ' - NO CLASS')
           else:
               course.append(d.format(date_format) + ' - NO CLASS')
    return course

def markdown(schedule, semester, year, templatedir):
    course = ['## ' + d + '\n' for d in schedule]
    course = [d + '[Fill in class plan]\n\n' if 'NO CLASS' not in d else d for d in course]
    md_args = ['--template=' + templatedir + '/syllabus.md', '--to=markdown',
            '--variable=semester:' + semester.capitalize(), '--variable=year:' + year]
    return pypandoc.convert_text('\n'.join(course), 'md', 'md', md_args)

def output(schedule, semester, year, fmt, templatedir, outfile):
    md = markdown(schedule, semester, year, templatedir)
    template = templatedir + '/syllabus.' + fmt if templatedir else ""
    if fmt == 'docx':
        template_arg = '--reference-doc=' + template
    else:
        template_arg = '--template=' + template
    pandoc_args = ['--standalone']
    pandoc_args.append(template_arg)
    output = pypandoc.convert_text(md, fmt, 'md', pandoc_args, outputfile=outfile)
    assert output == ''
