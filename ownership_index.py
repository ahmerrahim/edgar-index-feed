"""Build small CSV shards from public SEC indexes. No workbook input."""
import csv
import datetime as dt
import gzip
import os
import re
import time
import urllib.request
from pathlib import Path

today = dt.datetime.now(dt.timezone.utc).date()
since = today - dt.timedelta(days=45)
quarters = sorted({(day.year, (day.month - 1) // 3 + 1) for day in (since, today)})
records = set()
for year, quarter in quarters:
    url = f'https://www.sec.gov/Archives/edgar/full-index/{year}/QTR{quarter}/master.gz'
    req = urllib.request.Request(url, headers={'User-Agent': 'Public ownership filing index ' + os.environ['SEC_EDGAR_CONTACT']})
    with urllib.request.urlopen(req, timeout=90) as response:
        lines = gzip.decompress(response.read()).decode('latin1').splitlines()
    if 'CIK|Company Name|Form Type|Date Filed|Filename' not in lines:
        raise ValueError('Invalid SEC index')
    for line in lines:
        fields = line.split('|')
        if len(fields) != 5:
            continue
        cik, name, form, filed, path = fields
        if not re.fullmatch(r'(13F-(HR|NT)|(SC |SCHEDULE )13[DG])(/A)?', form):
            continue
        if not cik.isdecimal() or not (since.isoformat() <= filed <= today.isoformat()):
            continue
        match = re.fullmatch(r'edgar/data/(\d+)/(\d{10}-\d{2}-\d{6})\.txt', path)
        if not match:
            raise ValueError('Unexpected filing path')
        owner, accession = match.groups()
        link = f'https://www.sec.gov/Archives/edgar/data/{owner}/{accession.replace("-","")}/{accession}-index.htm'
        records.add((int(cik), form, filed, accession, link))
    time.sleep(0.5)
if not records or max(row[2] for row in records) < (today-dt.timedelta(days=7)).isoformat():
    raise ValueError('SEC index missing or stale')
output = Path('ownership-index')
output.mkdir(exist_ok=True)
stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
for shard in range(32):
    with (output / f'index-{shard}.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['CIK','Form','Filed','Accession','SEC filing','Index retrieved'])
        writer.writerows((*r, stamp) for r in sorted(records, key=lambda r:(r[2],r[3]),reverse=True) if r[0] % 32 == shard)
